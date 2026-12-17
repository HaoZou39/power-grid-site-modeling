from dataclasses import replace

import numpy as np
import pytest
import torch

from algorithms.routing.pilot_reference.tensor_runtime import TensorRunState
from algorithms.routing.pilot_reference.tensor_geometry import PilotTensorGeometry
from algorithms.routing.pilot_reference.tensor_population import TensorPopulation
from algorithms.routing.pilot_reference import tensor_variation as tensor
from algorithms.routing.pilot_reference import variation, refinement, mutation
from algorithms.routing.ranges import TowerRange
from modeling.routing.tensor_evaluator import TensorRouteEvaluator
from modeling.routing.tensor_queries import TensorRouteGeometry
from modeling.routing.tensor_types import TowerBatch
from modeling.routing.types import Route
from test_pilot_components import state_for
from test_pilot_tensor_runtime import native_config
from test_routing_context import make_problem


@pytest.fixture(params=["cpu", "cuda:0"])
def tensor_state(request):
    device = request.param
    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA unavailable")
    host = state_for(limit=4096)
    engine = TensorRouteEvaluator(host.problem, native_config(device))
    host.budget.evaluator = engine
    geometry = PilotTensorGeometry(TensorRouteGeometry(engine), host.config)
    state = TensorRunState(host, geometry, torch.Generator(device=device).manual_seed(123))
    try:
        yield state
    finally:
        geometry.close()
        engine.close()


def scored(state, paths):
    routes = [Route(np.asarray(path, dtype=float)) for path in paths]
    return state.score(TowerBatch.from_routes(routes, state.device), state.budget.window("initialization", len(paths)))


def record_decisions(state, start, *, native):
    decisions = []
    compare = state.better
    def checked(first, second, **kwargs):
        accepted = compare(first, second, **kwargs)
        if native:
            assert not bool((accepted & (second.ids < 0)).any())
            for index, take in zip(second.ids.tolist(), accepted.tolist()):
                if index >= start:
                    decisions.append(take)
        elif second.evaluation_index >= start:
            decisions.append(accepted)
        return accepted
    state.better = checked
    return decisions


@pytest.mark.parametrize("name", ["crossover", "shorten", "smooth", "straighten"])
def test_deterministic_operator_matches_cpu_requests_and_acceptance(tensor_state, name):
    state = tensor_state
    genes = [np.array([[8., 12.], [18., 11.]]), np.array([[10., 7.], [20., 9.]])]
    parents = scored(state, genes)
    cpu = state_for()
    first, second = [cpu.score(Route(g), cpu.budget.window("initialization", 1)) for g in genes]
    start = len(state.budget.records)
    cpu_decisions = record_decisions(cpu, 2, native=False)
    gpu_decisions = record_decisions(state, start, native=True)
    window = state.budget.window("offspring", 200)
    if name == "crossover":
        expected = variation.crossover(first, second, cpu, cpu.budget.window("offspring", 200))
        actual = tensor.crossover(parents.take([0]), parents.take([1]), state, window)
    else:
        expected = getattr(refinement, name)(first, cpu, cpu.budget.window("offspring", 200))
        actual = getattr(tensor, name)(parents.take([0]), state, window)
    reference = cpu.budget.records[2:]
    observed = state.budget.records[start:]
    assert len(reference) == len(observed)
    for (a, av), (b, bv) in zip(reference, observed):
        np.testing.assert_allclose(a.towers, b.towers, atol=1e-12, rtol=1e-12)
        np.testing.assert_allclose(av.objectives, bv.objectives, atol=1e-9, rtol=1e-10)
        assert av.is_feasible == bv.is_feasible
    np.testing.assert_allclose(expected.route.towers, actual.routes.routes()[0].towers, atol=1e-12, rtol=1e-12)
    assert gpu_decisions == cpu_decisions
    np.testing.assert_array_equal(parents.routes.routes()[0].towers, genes[0])
    if name == "crossover":
        result = tensor.crossover(parents.take([0]), parents.take([1]), state, state.budget.window("offspring", 1))
        assert bool((result.ids >= 0).all())
        before = len(state.budget.records)
        tensor.crossover(parents.take([0]), parents.take([1]), state, state.budget.window("offspring", 0))
        assert len(state.budget.records) == before


def test_crossover_keeps_endpoints_when_a_shorter_lane_is_inactive(tensor_state):
    state = tensor_state
    state.better = lambda first, second, **kwargs: torch.zeros(len(first), dtype=torch.bool, device=state.device)
    short, long = np.array([[8., 12.]]), np.array([[8., 12.], [14., 14.], [18., 11.], [22., 16.]])
    first = scored(state, [short, long])
    second = scored(state, [np.array([[10., 8.]]), np.array([[10., 8.], [16., 12.], [20., 10.], [24., 14.]])])
    result = tensor.crossover(first, second, state, state.budget.window("offspring", 50))
    ends = result.routes.routes()
    assert len(ends) == 2
    for route in ends:
        np.testing.assert_array_equal(route.points(state.problem.start, state.problem.end)[[0, -1]],
                                      [state.problem.start, state.problem.end])


def test_fixed_mutation_proposals_preserve_static_base_and_acceptance(tensor_state):
    state = tensor_state
    genes = np.array([[10., 10.], [19., 9.]])
    current = scored(state, [genes])
    cpu = state_for()
    first = cpu.score(Route(genes), cpu.budget.window("initialization", 1))
    cpu_decisions = record_decisions(cpu, 1, native=False)
    gpu_decisions = record_decisions(state, 1, native=True)
    # Both implementations receive identical polar proposals around tower zero.
    rng = np.random.RandomState(99)
    draws = rng.uniform(size=(state.core.mutation_tries, 2))
    radius = cpu.neighborhood_radius(cpu.adapter.path(first.route), 1)
    angles = draws[:, 0] * 2 * np.pi
    lengths = (state.core.mutation_min_fraction + draws[:, 1] * (1-state.core.mutation_min_fraction)) * radius
    proposals = genes[0] + lengths[:, None] * np.column_stack((np.cos(angles), np.sin(angles)))
    values = iter(draws.ravel())
    cpu.adapter.python_rng.randint = lambda *args: 1
    cpu.adapter.numpy_rng = type("Draws", (), {"uniform": lambda _, low, high: low + next(values) * (high-low)})()
    expected = mutation.mutate(first, cpu, cpu.budget.window("offspring", 200))
    actual = tensor.mutate(current, state, state.budget.window("offspring", 200),
                           indices=torch.tensor([0], device=state.device),
                           proposals=torch.tensor(proposals[:, None], device=state.device))
    observed = state.budget.records[1:]
    assert len(observed) == len(cpu.budget.records)-1
    for (a, _), (b, _) in zip(cpu.budget.records[1:], observed):
        np.testing.assert_allclose(a.towers, b.towers, atol=1e-12, rtol=1e-12)
    np.testing.assert_allclose(expected.route.towers, actual.routes.routes()[0].towers, atol=1e-12, rtol=1e-12)
    assert gpu_decisions == cpu_decisions
    before = len(state.budget.records)
    result = tensor.mutate(current, state, state.budget.window("offspring", 1),
                           indices=torch.tensor([0], device=state.device),
                           proposals=torch.tensor(proposals[:, None], device=state.device))
    assert len(state.budget.records) <= before+1 and bool((result.ids >= 0).all())
    np.testing.assert_array_equal(current.routes.routes()[0].towers, genes)


def test_parallel_mutations_match_individual_lanes_with_fixed_proposals(tensor_state):
    state = tensor_state
    parents = scored(state, [[[10., 10.], [19., 9.]], [[11., 12.]]])
    trials = torch.tensor([[[10.+i/20, 10.], [11., 12.+i/30]] for i in range(state.core.mutation_tries)], device=state.device, dtype=torch.float64)
    start = len(state.budget.records)
    actual = tensor.mutate(parents, state, state.budget.window("offspring", 200),
                           indices=torch.zeros(2, dtype=torch.long, device=state.device), proposals=trials)
    batch_records = state.budget.records[start:]
    for lane in range(2):
        expected = tensor.mutate(parents.take([lane]), state, state.budget.window("offspring", 200),
            indices=torch.tensor([0], device=state.device), proposals=trials[:, lane:lane+1])
        np.testing.assert_allclose(actual.routes.routes()[lane].towers, expected.routes.routes()[0].towers)
    assert len(batch_records) == 2*state.core.mutation_tries


def test_ordered_scoring_clips_before_objective_and_reuses_recent_identity(tensor_state):
    state = tensor_state
    routes = TowerBatch.from_routes([Route(np.array([[float(i), 10.]])) for i in [8, 10, 12]], state.device)
    allowed = torch.tensor([False, True, True], device=state.device)
    window = state.budget.window("offspring", 1)
    result = state.score(routes, window, allowed=allowed)
    assert result.ids.tolist() == [-1, 0, -1] and window.used == 1
    assert state.budget.counts == {"offspring": 1}
    assert state.reuse(routes, 0).ids.tolist() == [-1, 0, -1]
    assert state.reuse(routes, 1).ids.tolist() == [-1, -1, -1]


def test_offspring_zero_budget_returns_only_completed_and_reuses_rechecked_parent(tensor_state, monkeypatch):
    state = tensor_state
    parent = scored(state, [[[14., 10.]]])
    state.config = replace(state.config, pilot=replace(state.config.pilot, enabled_mechanisms=["nearby_crossover"],
        core=replace(state.core, crossover_probability=1.)))
    state.core = state.config.pilot.core
    def crossover(a, b, state, window, **kwargs):
        state.score(a.routes, window)
        return a
    monkeypatch.setattr(tensor, "crossover", crossover)
    monkeypatch.setattr(tensor, "encode_candidate", lambda *args: parent.routes)
    result = tensor.offspring(parent, parent, TowerRange(0, 4, 4), state, state.budget.window("offspring", 1))
    assert result.ids.tolist() == [1] and len(state.budget.records) == 2
    exhausted = tensor.offspring(parent, parent, TowerRange(0, 4, 4), state, state.budget.window("offspring", 0))
    assert exhausted.ids.tolist() == parent.ids.tolist()


def test_offspring_preserves_scored_shorten_and_encodes_forced_probe(tensor_state, monkeypatch):
    state = tensor_state
    state.config = replace(state.config, pilot=replace(state.config.pilot, enabled_mechanisms=["shorten"]))
    parent = scored(state, [[[8., 8.], [20., 8.]], [[8., 8.], [20., 8.]]])
    shortened = TowerBatch.from_routes([Route([[14., 8.]]), Route([[13., 8.]])], state.device)
    monkeypatch.setattr(tensor, "shorten", lambda current, state, window: state.score(shortened, window))
    hints = []
    def encode(best, hint, *args):
        hints.extend(hint.tolist())
        return parent.routes.take([0])
    monkeypatch.setattr(tensor, "encode_candidate", encode)
    window = state.budget.window("offspring", 5)
    result = tensor.offspring(parent, parent, TowerRange(0, 2, 3), state, window,
                              target_count=torch.tensor([3, 2], device=state.device),
                              preserve_shortens=True, forced_target_index=0)
    assert hints == [3]
    assert result.routes.counts.tolist() == [2, 1]
    assert result.ids.tolist() == [4, 3]
    assert window.used == 3
    assert state.diagnostics["shorten_retained_offspring"] == state.diagnostics["shorten_forced_targets"] == 1


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_straighten_aligns_multi_tower_curve_and_slides_around_chord_obstacle(device):
    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA unavailable")
    # Curve of three turn towers on flat clear ground -> anchor-chord turns all 3 into 0° straight towers.
    landuse = np.zeros((32, 32), dtype=np.int32)
    problem = make_problem(landuse=landuse, start=(2.5, 16.5), end=(29.5, 16.5))
    problem = replace(problem, constraints=replace(problem.constraints, max_span_m=12.0, tower_radius_m=1.0))
    host = state_for(problem=problem, limit=256)
    engine = TensorRouteEvaluator(problem, native_config(device))
    host.budget.evaluator = engine
    geometry = PilotTensorGeometry(TensorRouteGeometry(engine), host.config)
    state = TensorRunState(host, geometry, torch.Generator(device=device).manual_seed(7))
    try:
        curved = np.array([[9.5, 18.5], [16.0, 19.5], [22.5, 18.5]])
        current = scored(state, [curved])
        before_cost = float(current.values.objectives[0, 0])
        result = tensor.straighten(current, state, state.budget.window("offspring", 64))
        after_cost = float(result.values.objectives[0, 0])
        after_towers = result.routes.routes()[0].towers
        assert after_cost == 3 * problem.tower_pricing.flat_straight_wan < before_cost
        np.testing.assert_allclose(after_towers[:, 1], 16.5, atol=1e-9)
    finally:
        geometry.close()
        engine.close()

    # No-tower zone directly at chord midpoint (16, 16.5): longitudinal slide keeps tower strictly collinear (0°).
    no_tower = [[(15.0, 15.0), (17.0, 15.0), (17.0, 18.0), (15.0, 18.0)]]
    problem2 = make_problem(landuse=np.zeros((32, 32), dtype=np.int32), start=(2.5, 16.5), end=(29.5, 16.5),
                            no_tower_zones=no_tower)
    problem2 = replace(problem2, constraints=replace(problem2.constraints, max_span_m=18.0, tower_radius_m=1.0))
    host2 = state_for(problem=problem2, limit=256)
    engine2 = TensorRouteEvaluator(problem2, native_config(device))
    host2.budget.evaluator = engine2
    geometry2 = PilotTensorGeometry(TensorRouteGeometry(engine2), host2.config)
    state2 = TensorRunState(host2, geometry2, torch.Generator(device=device).manual_seed(7))
    try:
        offset = np.array([[16.0, 20.5]])
        current2 = scored(state2, [offset])
        assert float(current2.values.objectives[0, 0]) == problem2.tower_pricing.flat_turn_wan
        result2 = tensor.straighten(current2, state2, state2.budget.window("offspring", 64))
        towers2 = result2.routes.routes()[0].towers
        assert float(result2.values.objectives[0, 0]) == problem2.tower_pricing.flat_straight_wan
        assert abs(float(towers2[0, 1]) - 16.5) < 1e-9
    finally:
        geometry2.close()
        engine2.close()


def test_zero_straightening_probability_preserves_scalar_random_stream(monkeypatch):
    state = state_for()
    state.config = replace(state.config, pilot=replace(state.config.pilot, enabled_mechanisms=["straighten"],
        core=replace(state.core, straighten_probability=0.)))
    parent = state.score(Route([[14., 10.]]), state.budget.window("initialization", 1))
    monkeypatch.setattr(variation, "encode_candidate", lambda *args: parent.route)
    before = state.adapter.python_rng.getstate()
    variation.offspring(parent, parent, TowerRange(0, 2, 3), state, state.budget.window("offspring", 1))
    assert state.adapter.python_rng.getstate() == before


def test_zero_straightening_probability_preserves_tensor_random_stream(tensor_state, monkeypatch):
    state = tensor_state
    state.config = replace(state.config, pilot=replace(state.config.pilot, enabled_mechanisms=["straighten"],
        core=replace(state.core, straighten_probability=0.)))
    state.core = state.config.pilot.core
    parent = scored(state, [[[14., 10.]]])
    monkeypatch.setattr(tensor, "encode_candidate", lambda *args: parent.routes)
    before = state.generator.get_state()
    tensor.offspring(parent, parent, TowerRange(0, 2, 3), state, state.budget.window("offspring", 1))
    assert torch.equal(before, state.generator.get_state())


def test_straighten_uses_each_routes_endpoint_in_a_mixed_batch(tensor_state):
    state = tensor_state
    curved = np.array([[9., 10.], [15., 11.], [21., 10.]])
    longer = np.array([[7., 8.], [12., 8.], [17., 8.], [23., 8.]])
    alone = tensor.straighten(scored(state, [curved]), state, state.budget.window("offspring", 64))
    mixed = scored(state, [longer, curved, np.empty((0, 2))])
    result = tensor.straighten(mixed, state, state.budget.window("offspring", 64))
    expected = np.linspace(state.problem.start, state.problem.end, len(curved) + 2)[1:-1]
    np.testing.assert_allclose(alone.routes.routes()[0].towers, expected, atol=1e-10)
    np.testing.assert_allclose(result.routes.routes()[1].towers, expected, atol=1e-10)
    torch.testing.assert_close(result.values.objectives[1], alone.values.objectives[0])


def test_corridor_lookahead_backup_matches_scalar_neighbors():
    import math
    from types import SimpleNamespace
    from algorithms.routing.pilot_reference.cd_lookahead import CorridorDimensionLookahead
    from config.project_config import load_default_config

    profile = load_default_config().routing.pilot.lookahead
    controller = CorridorDimensionLookahead(profile)
    keys = [(1, 0, -1), (0, 2, 0)]
    controller.dim_stats = {(keys[0], 3): [2., 0.8], (keys[1], 4): [1., 0.1]}
    controller.global_dim_stats = {3: [2., 0.8], 4: [1., 0.1]}
    controller.dim_transitions = {(keys[0], 4, 3): [5., 4.]}
    controller.total_dim_obs = 3.
    for upper in (3, 5):
        counts = range(3, upper + 1)
        reward, values = {}, {}
        for signature in keys:
            for k in counts:
                r, bonus = controller._raw_dim_reward(signature, k, math.log(4.))
                prior = 0.02 * (upper - k) / max(1, upper - 3)
                reward[signature, k] = r + prior
                values[signature, k] = r + bonus + prior
        for _ in range(profile.horizon):
            updated = {}
            for sig, k in values:
                candidates = [values[sig, k], reward[sig, k] + profile.discount * values[sig, k]]
                for neighbor in (k - 1, k + 1):
                    if neighbor in counts:
                        weight = 0.75 if (sig, k, neighbor) == (keys[0], 4, 3) else 0.55
                        future = weight * values[sig, neighbor] + (1 - weight) * values[sig, k]
                        candidates.append(reward[sig, neighbor] + profile.discount * future)
                updated[sig, k] = max(candidates)
            values = updated
        controller._run_bellman_value_iteration(SimpleNamespace(lower=3, upper=upper), SimpleNamespace(count=lambda _: None))
        assert controller.bellman_v_dim == values


def test_q_learning_uses_configured_corridor_bins():
    from types import SimpleNamespace
    from algorithms.routing.pilot_reference.cd_q_learning import CorridorDimensionQLearner
    from config.project_config import load_default_config

    config = load_default_config().routing.pilot
    agent = CorridorDimensionQLearner(config.q_learning)
    shapes = torch.zeros(1, 16, 2, dtype=torch.float64)
    shapes[:, :, 1] = 20.
    problem = SimpleNamespace(start=(0., 0.), end=(100., 0.), constraints=SimpleNamespace(max_span_m=200.))
    original = SimpleNamespace(problem=problem, core=config.core)
    wider = SimpleNamespace(problem=problem, core=replace(config.core, corridor_separation_factor=.50))
    assert agent._signatures(shapes, original) == [(1, 1, 1)]
    assert agent._signatures(shapes, wider) == [(0, 0, 0)]


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_contextual_q_learning_credits_actual_merge_and_single_delete(device):
    from contextlib import closing

    from algorithms.routing.pilot_reference.cd_contextual_q_learning import ContextualDimensionQLearner
    from algorithms.routing.pilot_reference.tensor_population import ranked
    from config.project_config import load_default_config
    from modeling.routing.types import RoutingConstraints

    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA unavailable")
    problem = make_problem(landuse=np.zeros((40, 50), dtype=np.int32), start=(10, 20), end=(40, 20),
                           constraints=RoutingConstraints(15, 0.4, 90, 0, 0))
    base = load_default_config().routing
    config = replace(native_config(device), pilot=replace(base.pilot, enabled_mechanisms=["shorten"]))
    host = state_for(problem, config)
    with closing(TensorRouteEvaluator(problem, config)) as engine:
        host.budget.evaluator = engine
        geometry = PilotTensorGeometry(TensorRouteGeometry(engine), config)
        try:
            state = TensorRunState(host, geometry, torch.Generator(device=device).manual_seed(123))
            parents = scored(state, [[[19., 20.], [31., 20.]], [[18., 22.], [20., 22.], [30., 22.]]])
            bounds = TowerRange(1, 1, 4)
            learner = ContextualDimensionQLearner(config.pilot.contextual_q_learning)
            ranks, _ = ranked(parents, config, geometry.geometry.workspace_bytes)
            learner.observe_population(parents, ranks, state, bounds)
            learner.total_updates = 1
            learner.b.zero_()
            learner.b[4, 0], learner.b[0, 0] = 5.0, 2.0

            window = state.budget.window("offspring", 16)
            children = tensor.offspring(parents, parents, bounds, state, window,
                                        preserve_shortens=True, controller=learner)
            assert learner.merge_mask().tolist() == [True, False]
            assert children.routes.counts.tolist() == [1, 2]
            assert bool((children.values.violation <= 0).all())
            learner.record_selection_feedback(children, bounds, state)
            assert state.diagnostics["cd_ctx_merge_accepts"] == 1
            assert state.diagnostics["cd_ql_offpolicy_shortens"] == 1
            assert state.diagnostics["cd_ctx_td_bootstraps"] == 2
            assert learner.b[1, 0] > 0 and learner.total_updates == 3
            assert learner.merge_mask() is None
        finally:
            geometry.close()


def test_q_learning_replay_reads_sweep_snapshot_and_keeps_recent_experiences():
    from copy import deepcopy
    from types import SimpleNamespace
    from algorithms.routing.pilot_reference.cd_q_learning import CorridorDimensionQLearner
    from config.project_config import load_default_config

    profile = replace(load_default_config().routing.pilot.q_learning, replay_capacity=4)
    ql = CorridorDimensionQLearner(profile)
    corridor = (1, 1, 1)
    for k in range(1, 6):
        for action in range(max(1, k - 1), min(5, k + 1) + 1):
            ql.q_var[(corridor, k, action)] = [4., .32]
            ql.q_pool[(k, action)] = [4., .32]
    chain = [(corridor, k, k - 1, .32, corridor, k - 1, True) for k in range(2, 6)]
    ql.replay_buffer.extend([chain[0], *chain])
    assert list(ql.replay_buffer) == chain
    ql.q_vns_corridor[corridor] = [4., .35]
    ql.q_vns[(corridor, 1)] = [4., .35]
    changed = deepcopy(ql)
    changed.q_vns[(corridor, 1)][1] = 1.10
    state = SimpleNamespace(count=lambda _: None)
    for agent in (ql, changed):
        agent._run_experience_replay(1, 5, state)
    for k in range(2, 5):
        key = (corridor, k, k - 1)
        assert changed.q_var[key][1] > ql.q_var[key][1]
    assert changed.q_var[(corridor, 5, 4)] == ql.q_var[(corridor, 5, 4)]


@pytest.mark.parametrize("low,high,limit", [(0.001, 1000., 8), (8e307, 1.1e308, 12)])
def test_q_learning_elite_quotas_stay_within_the_phase_budget(tensor_state, low, high, limit):
    from algorithms.routing.pilot_reference.cd_q_learning import CorridorDimensionQLearner

    state = tensor_state
    state.core = replace(state.core, corridor_separation_factor=.01)
    profile = replace(state.config.pilot.q_learning, weight_low=low, weight_high=high)
    controller = CorridorDimensionQLearner(profile)
    towers = [[[12., 8. + offset]] for offset in range(4)]
    population = scored(state, towers)
    assert (population.values.violation == 0).all()
    population.values.objectives[:] = population.values.objectives[0]
    controller.route_refinements = {
        np.asarray(route, dtype=np.float64).tobytes(): 1 for route in towers[1:]
    }
    rank = torch.zeros(4, device=state.device, dtype=torch.long)
    crowding = torch.zeros(4, device=state.device, dtype=torch.float64)
    priority, _, quota, _ = controller.select_elites_and_quotas(population, rank, crowding, state, limit)
    assert len(priority) == 4 and (quota >= 1).all()
    assert quota.sum().item() == limit
