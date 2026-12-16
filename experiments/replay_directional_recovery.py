"""Paired archived routing replays. Run with PYTHONPATH pointing at the version under test."""

import argparse
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import time
import sys

import numpy as np
from algorithms.routing.search import routing_search
from algorithms.routing.strict_seed import eligible
from config.project_config import RoutingConfig
from config.routing_task import RoutingRunConfig, resolve_new_engineering
from experiments.compute_resources import cpu_thread_scope
from experiments.launch_routing_run import problem_from_snapshot
from experiments.routing_output import write_routing_outputs
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.geometry import horizontal_tortuosity
from modeling.routing.types import Route, RoutingFrame

CASES = {
    "dense": "1797397520514", "collab": "1796619329140", "ling": "1796470339573",
    "other": "1796653577851", "regular": "1796570563606", "nine_a": "1796619164790",
    "nine_b": "1796619631545", "chord": "1796619329140",
}


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inputs(root, case, seed, small, device):
    archive, = root.glob("*_" + CASES[case])
    snap = archive / "scene_snapshot"
    meta = read(snap / "data_metadata.json")
    hashes = {name: digest(snap / name) for name in meta["input_hashes"]}
    if hashes != meta["input_hashes"]:
        raise ValueError(f"{case}: archived inputs have changed")
    saved = read(archive / "resolved_config.json")
    override = {"flat_straight_wan", "flat_turn_wan", "mountain_straight_wan",
                "mountain_turn_wan", "steel_pipe_wan", "parallel_line_clearance_m", "highrise_clearance_m"}
    raw = {k: v for k, v in saved.items() if k in RoutingRunConfig.model_fields and k not in override}
    if case == "chord":
        report = read(root / "validation/global-generalization-20261207/runs/stress-collab-chord/66031/baseline/audit.json")
        frame = RoutingFrame.from_metadata(meta)
        for name, xy in zip(("start", "end"), report["endpoints"], strict=True):
            lng, lat = frame.to_wgs84(xy)
            raw[name] = dict(lng=lng, lat=lat)
    task = RoutingRunConfig.model_validate(resolve_new_engineering(
        dict(raw, voltage_kv=110, icing_return_period_years=50)))
    a = task.algorithm
    updates = dict(devices=[device], cpu_threads=2, seed=seed, context_cache_mib=0,
                   flow_matching=replace(a.flow_matching, mode="off"))
    if small:
        updates.update(popsize=48, max_generations=4)
    task = task.model_copy(update={"algorithm": a.model_copy(update=updates)})
    p = problem_from_snapshot(snap, task, meta)
    return task, p, meta, hashes


def verify(folder, p):
    manifest = read(folder / "routing_portfolio_manifest.json")
    assert manifest["status"] == "complete"
    docs = read(folder / "routes_all_pareto.json")
    rows = {r["id"]: r for r in docs.get("screened_routes", docs["routes"])}
    checks = []
    reference = RouteEvaluator(p)
    for rid in manifest["filtered_route_ids"]:
        row = rows[rid]
        chosen = row.get("terrain_variant", row)
        xy = np.array([[q["x"], q["y"]] for q in chosen["points"]])
        np.testing.assert_allclose(xy[[0, -1]], [p.start, p.end], atol=1e-7, rtol=0)
        route = Route(xy[1:-1])
        ev = reference.evaluate(route, report=True)
        assert eligible(p, route, ev, manifest["max_tortuosity"]) and not any(ev.violations.values())
        k = horizontal_tortuosity(xy)
        np.testing.assert_allclose(chosen["tortuosity_k"], k, atol=1e-10, rtol=0)
        np.testing.assert_allclose([chosen["objectives"][key] for key in p.objective_names], ev.objectives)
        checks.append(dict(id=rid, cost=ev.objectives[0], k=k,
                           length_m=ev.objectives[1], towers=len(route.towers),
                           xy_sha256=hashlib.sha256(xy.astype("<f8").tobytes()).hexdigest()))
    assert len(checks) == manifest["filtered_count"]
    return checks


def run(args):
    task, p, meta, hashes = inputs(args.root, args.case, args.seed, args.small, args.device)
    config = RoutingConfig(**task.algorithm.model_dump())
    folder = args.out / args.case / str(args.seed)
    folder.mkdir(exist_ok=True, parents=True)
    settings = {**task.model_dump(), "algorithm": asdict(config)}
    frozen = json.dumps(dict(config=settings, hashes=hashes, metadata=meta), sort_keys=True)
    fingerprint = hashlib.sha256(frozen.encode()).hexdigest()
    (folder / "frozen.json").write_text(frozen)
    started = time.perf_counter()
    with cpu_thread_scope(2):
        result = routing_search(p, config)
        elapsed = time.perf_counter() - started
        recovery = result.execution.get("initialization_recovery", {})
        (folder / "search.json").write_text(json.dumps(recovery, allow_nan=False))
        write_routing_outputs(folder, p, result, settings, meta, elapsed)
        checks = verify(folder, p)
    audit = dict(case=args.case, seed=args.seed, fingerprint=fingerprint, recovery=recovery,
                 seconds=time.perf_counter() - started, search_s=elapsed, generations=result.generation_count,
                 evaluations=result.evaluation_count, filtered=len(checks), checks=checks,
                 stop_reason=result.stop_reason, feasible=sum(ev.is_feasible for ev in result.evaluations),
                 first_feasible_s=min((float(t) for ev, t in zip(result.evaluations, result.evaluation_times_s)
                                       if ev.is_feasible), default=None),
                 best=min((c["cost"] for c in checks), default=None))
    if sys.platform.startswith("linux"):
        import resource
        audit["peak_rss_mib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    (folder / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, allow_nan=False, indent=2))
    print(args.case, args.seed, recovery.get("status"), len(checks), audit["best"], round(audit["seconds"], 2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True, help="Archive outputs directory")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--case", choices=CASES, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--small", action="store_true")
    parser.add_argument("--device", default="cpu")
    run(parser.parse_args())
