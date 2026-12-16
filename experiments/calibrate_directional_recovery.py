"""Calibrate on synthetic routing obstacles only. No archived endpoints or geometries."""
import json
from dataclasses import asdict, replace
from pathlib import Path
from statistics import median
import sys

import numpy as np

from algorithms.routing.global_recovery import recover_global_seed
from algorithms.routing.strict_seed import eligible
from config.project_config import load_default_config
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.context import build_routing_problem
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.types import RoutingConstraints, RoutingFrame


def rectangle(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def scenarios():
    for y, gap, width, offset in [(120, 8, 120, 0), (140, 6, 156, -20), (100, 0, 135, 10),
                                  (92, 10, 85, 18), (120, 15, 82, 5), (130, 6, 140, 6)]:
        low = y + offset
        left, right = 184 - width // 2, 184 + width // 2
        zones = [rectangle(left, 47, right, low), rectangle(left, low + gap, right, 199)]
        shape = (256, 368)
        p = build_routing_problem(np.zeros(shape), np.zeros(shape, np.uint8), np.empty((0, 4)),
                                  np.empty(0, np.int8), None, (18, y), (350, y),
                                  RoutingFrame("EPSG:32651", (1, 0, 221000, 0, -1, 3046000), 368, 256),
                                  RoutingConstraints(88, 8., 90., 0., 0.), no_tower_zones=zones, no_cross_zones=zones)
        yield CompiledRouteEvaluator(p)


def score(cases, limits, k):
    results = []
    for e in cases:
        r, info = recover_global_seed(e, max_tortuosity=k, limits=limits)
        if r is not None:
            assert eligible(e.problem, r, RouteEvaluator(e.problem).evaluate(r), k)
        results.append([r is not None, info["elapsed_s"], info["span_checks"], info.get("selected_strategy")])
    return results


def main(folder):
    settings = load_default_config()
    cases = list(scenarios())
    k = settings.routing_result.max_tortuosity
    limits = replace(settings.routing_global_recovery, grid_steps_m=[16, 8], max_landings=18,
                     sampling_windows=[[10., 2.], [18., 5.]], corridor_band_m=42.)
    trials = {"distinct_distance_m": [20, 40, 60], "duplicate_fraction": [.7, .8, .9],
              "local_repair_seconds": [.5, 1., 2.], "lookahead_layers": [1, 2],
              "guidance_strength": [1., 2., 4.], "corridor_limit": [1, 3, 5]}
    score(cases, limits, k)
    outputs = []
    for field, values in trials.items():
        rankings = []
        for v in values:
            runs = [score(cases, replace(limits, **{field: v}), k) for _ in range(3)]
            wins = sum(yes for run in runs for yes, *_ in run)
            elapsed = median(sum(r[1] for r in run) for run in runs)
            checks = sum(r[2] for run in runs for r in run)
            rankings.append((-wins, elapsed, checks, v))
            outputs.append({"field": field, "value": v, "wins": wins, "seconds": elapsed,
                            "checks": checks, "runs": runs})
            print(field, v, wins, round(elapsed, 3), checks, [row[-1] for row in runs[-1]], flush=True)
        limits = replace(limits, **{field: min(rankings)[-1]})
    frozen = {field: asdict(limits)[field] for field in trials}
    folder.mkdir(exist_ok=True, parents=True)
    (folder / "calibration.json").write_text(json.dumps(dict(frozen=frozen, trials=outputs), indent=2))
    print(frozen)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
