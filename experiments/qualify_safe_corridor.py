"""Blind endpoint qualification. Run the script with PYTHONPATH set to the build under test."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from experiments import replay_directional_recovery as replay
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.types import Route

SEEDS = (123, 66031, 66032)


def witnesses(root, case, count, seed):
    """Independent sampled graph. Only endpoint pairs are exported to the runner."""
    _, p, _, hashes = replay.inputs(root, case, seed, True, "cpu")
    rng = np.random.default_rng(seed)
    fast = CompiledRouteEvaluator(p)
    xy = rng.random((150000, 2)) * [p.frame.width, p.frame.height]
    xy = xy[fast.towers_allowed(xy)][:2500]
    if p.building_clearance_filter_m:
        gap = p.building_clearance_filter_m
        xy = xy[p.building_index.gaps(xy, p.constraints.tower_radius_m, gap) >= gap]
    left, right = cKDTree(xy).query_pairs(p.constraints.max_span_m, output_type="ndarray").T
    lengths = np.linalg.norm(xy[left] - xy[right], axis=1)
    valid = lengths >= 2 * p.constraints.tower_radius_m
    for group in np.array_split(np.flatnonzero(valid), len(left) // 8192 + 1):
        valid[group] = fast.spans_allowed(xy[left[group]], xy[right[group]])
    graph = csr_matrix((lengths[valid], (left[valid], right[valid])), shape=(len(xy), len(xy)))
    sources = rng.permutation(len(xy))[:300]
    dist, pred = dijkstra(graph, directed=False, indices=sources, return_predecessors=True)
    direct = np.linalg.norm(xy[sources, None] - xy, axis=2)
    detour = dist / np.maximum(1., direct)
    selected = []
    # Prefer a diverse set of obstructed pairs, with enough distance for multiple spans.
    pairs = np.argwhere((direct >= 200) & np.isfinite(dist) & (detour > 1.55))
    for i, j in pairs[np.argsort(-detour[tuple(pairs.T)], kind="stable")]:
        start, end = xy[sources[i]], xy[j]
        if any(min(np.linalg.norm(start - a) + np.linalg.norm(end - b),
                   np.linalg.norm(start - b) + np.linalg.norm(end - a)) < 250 for a, b in selected):
            continue
        path = [j]
        while path[-1] != sources[i]:
            path.append(pred[i, path[-1]])
        if len(path) < 5:
            continue
        route = Route(xy[path[::-1][1:-1]])
        checked = RouteEvaluator(replace(p, start=start, end=end)).evaluate(route, report=True)
        if checked.is_feasible:
            selected.append((start, end))
            yield dict(case=case, endpoints=[start.tolist(), end.tolist()], hashes=hashes), dict(
                towers=route.towers.tolist(), k=float(detour[i, j]), objectives=checked.objectives.tolist())
            if len(selected) == count:
                break


def run_case(args, pair, seed):
    if pair in replay.CASES:
        replay.run(argparse.Namespace(root=args.root, out=args.out, case=pair, seed=seed, device="cpu", small=args.small))
        return
    data = json.loads(args.manifest.read_text())[pair]
    original = replay.inputs

    def load(root, name, seed, small, device):
        task, problem, meta, hashes = original(root, data["case"], seed, small, device)
        if data["hashes"] != hashes:
            raise ValueError("witness map changed")
        a, b = map(np.asarray, data["endpoints"])
        updates = {}
        for key, point in zip(("start", "end"), (a, b), strict=True):
            lng, lat = problem.frame.to_wgs84(point)
            updates[key] = getattr(task, key).model_copy(update=dict(lng=lng, lat=lat))
        return task.model_copy(update=updates), replace(problem, start=a, end=b), meta, hashes

    replay.inputs = load
    replay.run(argparse.Namespace(root=args.root, out=args.out, case=pair, seed=seed, device="cpu", small=args.small))


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("action", choices=["freeze", "run", "single"])
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--manifest", type=Path)
    cli.add_argument("--cases", nargs="+")
    cli.add_argument("--seeds", nargs="+", type=int, default=SEEDS)
    cli.add_argument("--count", type=int, default=4)
    cli.add_argument("--jobs", type=int, default=4)
    cli.add_argument("--small", action="store_true")
    cli.add_argument("--resume", action="store_true", help="Reuse successful audits of the same frozen build")
    args = cli.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.action == "freeze":
        pairs, answers = {}, {}
        for case in args.cases:
            for i, (row, witness) in enumerate(witnesses(args.root, case, args.count, args.seeds[0])):
                name = f"{case}-{i}"
                pairs[name], answers[name] = row, witness
                print(name, witness["k"], flush=True)
        for name, data in [("endpoints", pairs), ("witnesses", answers)]:
            with (args.out / f"{name}.json").open("x") as f:
                json.dump(data, f, indent=2, allow_nan=False)
    elif args.action == "single":
        run_case(args, args.cases[0], args.seeds[0])
    else:
        def worker(job):
            case, seed = job
            if args.resume and (args.out / case / str(seed) / "audit.json").is_file():
                return 0
            cmd = [sys.executable, __file__, "single", "--root", str(args.root), "--out", str(args.out),
                   "--cases", case, "--seeds", str(seed)]
            if args.manifest:
                cmd += ["--manifest", str(args.manifest)]
            if args.small:
                cmd += ["--small"]
            with (args.out / f"{case}-{seed}.log").open("w") as log:
                status = subprocess.call(cmd, stdout=log, stderr=subprocess.STDOUT)
            print(case, seed, status, flush=True)
            return status
        cases = args.cases or (json.loads(args.manifest.read_text()) if args.manifest else replay.CASES)
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            statuses = list(pool.map(worker, [(case, seed) for case in cases for seed in args.seeds]))
        if any(statuses):
            raise SystemExit("one or more runs failed")


if __name__ == "__main__":
    main()
