from dataclasses import replace

import numpy as np
import pytest

from algorithms.common.nsga2 import Individual
from algorithms.routing import components, global_recovery, initial_recovery
from algorithms.routing.initial_population import InitialPopulation
from algorithms.routing.pilot_reference.adapter import PilotAdapter
from algorithms.routing.pilot_reference.driver import PilotInitialPopulation
from algorithms.routing.pilot_reference.runtime import RunState
from algorithms.routing.ranges import TowerRange
from algorithms.routing.search import routing_search
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.types import Route
from test_pilot_tensor_driver import full_config
from test_routing_context import make_problem
from test_routing_search import small_config


def fixed_initial_route(monkeypatch, route):
    """Supply one known seed and record the entries passed into the real driver."""
    builtin = components.builtin_components
    driver_input = {}

    def configured(config):
        normal = builtin(config)

        def initialize(evaluator, config, rng, budget, report):
            checked = budget.window("initialization", 1).evaluate(route)
            count = len(route.towers)
            item = Individual(route.towers, checked.objectives, checked.violation)
            args = ([item] * config.popsize, TowerRange(0, count, count), {}, [(route, checked)])
            if config.search_strategy == "standard":
                return InitialPopulation(*args)
            cpu = CompiledRouteEvaluator(evaluator.problem)
            state = RunState(PilotAdapter(cpu, config.seed), config, budget, report)
            state.remember()
            return PilotInitialPopulation(*args, state)

        def evolve(evaluator, config, initial, budget, rng, report):
            driver_input.update(initial=initial, records=budget.records.copy())
            return normal.driver(evaluator, config, initial, budget, rng, report)

        return components.SearchComponents(initialize, evolve)

    monkeypatch.setattr(components, "builtin_components", configured)
    return driver_input


def test_normal_initialization_skips_the_planner(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("a qualified original route should bypass strict search")

    monkeypatch.setattr(initial_recovery, "recover_strict_seed", unexpected)
    monkeypatch.setattr(global_recovery, "recover_global_seed", unexpected)
    result = routing_search(make_problem(), small_config())
    assert result.execution["initialization_recovery"]["status"] == "skipped"
    assert result.execution["phase_evaluations"].get("initialization_recovery", 0) == 0
    assert result.pareto_indices


@pytest.mark.parametrize("backend", ["numpy", "tensor", "pilot_tensor"])
def test_recovered_route_reaches_real_evolution_and_exact_archive(monkeypatch, backend):
    # Exercise the original one-route fallback in isolation.
    cfg = initial_recovery.load_default_config()
    monkeypatch.setattr(initial_recovery, "load_default_config", lambda: replace(
        cfg, routing_geometry_seed=replace(cfg.routing_geometry_seed, enabled=False)))
    p = make_problem(no_cross_zones=[[[12, 4], [18, 4], [18, 14], [12, 14]]])
    initial_route = Route(np.empty((0, 2)))
    assert not RouteEvaluator(p).evaluate(initial_route).is_feasible
    observed = fixed_initial_route(monkeypatch, initial_route)
    config = (full_config(["cpu"], generations=1) if backend == "pilot_tensor"
              else replace(small_config(), evolution_backend=backend, max_generations=1))
    def unexpected(*args, **kwargs):
        pytest.fail("successful ordinary recovery should bypass whole-map search")

    monkeypatch.setattr(global_recovery, "recover_global_seed", unexpected)
    result = routing_search(p, config)
    recovery = result.execution["initialization_recovery"]
    assert recovery["selected_stage"] == "default" and "global_recovery" not in recovery
    assert recovery["status"] == "found" and recovery["tower_count"] > 0
    assert result.initialization_evaluations == 2
    assert result.execution["phase_evaluations"]["initialization_recovery"] == 1
    assert result.generation_count == 1 and result.pareto_indices
    seed, checked = observed["records"][1]
    initial = observed["initial"]
    assert checked.is_feasible and RouteEvaluator(p).evaluate(seed).is_feasible
    assert initial.bounds.initial_upper == len(seed.towers)
    assert any(np.array_equal(item.genes, seed.towers) for item in initial.population)
    assert any(np.array_equal(route.towers, seed.towers) for route, _ in initial.candidates)
    if backend == "pilot_tensor":
        assert initial.run_state.lookup(seed).evaluation_index == 1
        assert initial.run_state.detour_settings.routing_detour.enabled
    index = next(i for i, route in enumerate(result.routes) if np.array_equal(route.towers, seed.towers))
    assert result.evaluations[index].is_feasible and result.evaluation_indices[index] == 2


@pytest.mark.parametrize("gate", ["tortuosity", "building_clearance"])
@pytest.mark.parametrize("geometry", [True, False])
def test_try_short_seed_while_retaining_the_eligible_detour(monkeypatch, gate, geometry):
    cfg = initial_recovery.load_default_config()
    monkeypatch.setattr(initial_recovery, "load_default_config", lambda: replace(
        cfg, routing_geometry_seed=replace(cfg.routing_geometry_seed, enabled=geometry)))
    landuse = np.zeros((32, 32), dtype=np.int32)
    if gate == "building_clearance":
        landuse[10, 15] = 2
        p = replace(make_problem(landuse=landuse), building_clearance_filter_m=3.)
        route = Route(np.array([[15., 8.]]))
    else:
        p = make_problem()
        route = Route(np.array([[2., 24.], [28., 24.]]))
    assert RouteEvaluator(p).evaluate(route).is_feasible
    fixed_initial_route(monkeypatch, route)
    result = routing_search(p, small_config())
    if gate == "tortuosity":
        assert result.execution["initialization_recovery"]["retained_detour"]
        assert result.evaluations[0].is_feasible
    assert result.execution["initialization_recovery"]["status"] == "found"
    phase = "geometry_seed" if geometry else "initialization_recovery"
    assert result.execution["phase_evaluations"][phase] == 1


def test_search_continues_after_unsuccessful_recovery(monkeypatch):
    cfg = initial_recovery.load_default_config()
    monkeypatch.setattr(initial_recovery, "load_default_config", lambda: replace(
        cfg, routing_safe_corridor=replace(cfg.routing_safe_corridor, precheck="observe")))
    p = make_problem(no_cross_zones=[[[12, 0], [18, 0], [18, 32], [12, 32]]])
    config = small_config()
    result = routing_search(p, config)
    assert result.execution["initialization_recovery"]["status"] == "no_candidate"
    assert result.generation_count == config.max_generations and result.stop_reason == "generation_limit"
    assert not result.pareto_indices


def test_recovery_preserves_job_cancellation(monkeypatch):
    from backend.app.domain.jobs import JobCancelled

    fixed_initial_route(monkeypatch, Route(np.empty((0, 2))))
    p = make_problem(no_cross_zones=[[[12, 0], [18, 0], [18, 32], [12, 32]]])

    def cancel(progress, stage, message):
        if stage == "initialization":
            raise JobCancelled("cancel recovery")

    with pytest.raises(JobCancelled, match="cancel recovery"):
        routing_search(p, small_config(), cancel)


@pytest.mark.parametrize("enabled", [True, False])
def test_cascade_after_default_miss(monkeypatch, enabled):
    p = make_problem(no_cross_zones=[[[12, 4], [18, 4], [18, 14], [12, 14]]])
    observed = fixed_initial_route(monkeypatch, Route(np.empty((0, 2))))
    settings = initial_recovery.load_default_config()
    settings = replace(settings, routing_global_recovery=replace(settings.routing_global_recovery, enabled=enabled),
                       routing_geometry_seed=replace(settings.routing_geometry_seed, enabled=False))
    monkeypatch.setattr(initial_recovery, "load_default_config", lambda: settings)
    calls = []

    def miss(evaluator, **kwargs):
        calls.append("default")
        return None, {"status": "no_candidate"}

    monkeypatch.setattr(initial_recovery, "recover_strict_seed", miss)
    global_search = global_recovery.recover_global_seed

    def observe(evaluator, **kwargs):
        calls.append("global")
        return global_search(evaluator, **kwargs)

    monkeypatch.setattr(global_recovery, "recover_global_seed", observe)
    result = routing_search(p, replace(small_config(), max_generations=1))
    stats = result.execution["initialization_recovery"]
    assert result.generation_count == 1
    if enabled:
        assert calls == ["default", "global"]
        assert stats["default_recovery"]["status"] == "no_candidate"
        assert stats["global_recovery"]["status"] == "found"
        assert stats["selected_stage"] == "global" and stats["tower_count"] > 0
        seed, checked = observed["records"][1]
        assert checked.is_feasible and RouteEvaluator(p).evaluate(seed).is_feasible
        assert any(np.array_equal(ind.genes, seed.towers) for ind in observed["initial"].population)
        assert result.execution["phase_evaluations"]["initialization_recovery"] == 1
    else:
        assert calls == ["default"] and stats["status"] == "no_candidate"
        assert stats["selected_stage"] is None and "global_recovery" not in stats
