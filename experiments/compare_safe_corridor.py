"""Compare audited runs only after matching all input fingerprints and seeds."""

import argparse
import csv
import json
from pathlib import Path
from statistics import median

from experiments.qualify_safe_corridor import SEEDS
from experiments.replay_directional_recovery import CASES, read


def summarize(directory, case, seed, preferred_k):
    folder = directory / case / str(seed)
    a = read(folder / "audit.json")
    summary = read(folder / "run_summary.json")
    recovery = a["recovery"]
    proof = recovery.get("feasibility_check", {})
    extra = recovery.get("safe_corridor", {})
    rows = a["checks"]
    if (a["case"], a["seed"], a["filtered"]) != (case, seed, len(rows)):
        raise ValueError(f"Inconsistent audit in {folder}")
    return dict(source=directory.name, fingerprint=a["fingerprint"], displayed=len(rows),
                initialization=recovery.get("status"), retained_detour=recovery.get("retained_detour", False),
                feasible=summary["n_feasible"],
                best=a["best"], min_k=min((v["k"] for v in rows), default=None),
                short=sum(v["k"] <= preferred_k for v in rows),
                min_length_m=min((v["length_m"] for v in rows), default=None),
                seconds=a["seconds"], first_feasible_s=a.get("first_feasible_s"), rss_mib=a.get("peak_rss_mib"),
                stop=summary["stop_reason"], stage=recovery.get("selected_stage"),
                proof=proof.get("status"), reason=proof.get("reason"),
                added_s=proof.get("elapsed_s", 0) + extra.get("elapsed_s", 0),
                chains=len(extra.get("chains", [])), method=extra.get("method") or recovery.get("selected_stage"))


def aggregate(runs):
    def mid(key):
        values = [r[key] for r in runs if r[key] is not None]
        return median(values) if values else None

    return dict(success=sum(r["displayed"] > 0 for r in runs), valid=sum(r["feasible"] > 0 for r in runs),
                short=sum(r["short"] > 0 for r in runs), counts=[r["displayed"] for r in runs],
                cost=mid("best"), seconds=mid("seconds"), length_m=mid("min_length_m"), k=mid("min_k"),
                added_s=mid("added_s"), first_feasible_s=mid("first_feasible_s"))


def compare(root, previous, reserve):
    cases = read(root / "cases/endpoints.json") | read(root / "more/endpoints.json")
    if reserve:
        extra = read(root / "holdout/endpoints.json")
        for key in reserve:
            if key in cases:
                raise ValueError(f"Duplicate endpoint pair {key}")
            cases[key] = extra[key]
    audits, results = [], {}
    for case in [*CASES, *cases]:
        if case in CASES:
            dirs = [previous, root / "real_equal", root / "real_visible", root / "real_expanded",
                    root / "real_discrete", root / "real"]
        else:
            dirs = [root / ("reserve" if case in reserve else "baseline"), root / "equal", root / "visible",
                    root / "expanded2", root / "discrete_vs", root / "final"]
        preferred_k = {s: read(dirs[0] / case / str(s) / "routing_portfolio_manifest.json")["max_tortuosity"]
                       for s in SEEDS}
        runs = {}
        for label, directory in zip(("base", "time", "display", "expanded", "discrete", "final"), dirs, strict=True):
            runs[label] = []
            for index, seed in enumerate(SEEDS):
                k = preferred_k[seed]
                row = summarize(directory, case, seed, k)
                if label in ("expanded", "discrete", "final"):
                    # When only long initial routes exist, all three builds use the same short
                    # search and never enter their distinct extra phases. Count that run once.
                    if row["initialization"] == "skipped" and runs["base"][index]["initialization"] != "skipped":
                        row = summarize(root / "shortened", case, seed, k)
                        if not row["retained_detour"] or row["added_s"] or row["proof"]:
                            raise ValueError(f"Unexpected additional phase in {case}/{seed}")
                    elif (root / "guarded" / case).is_dir():
                        # Use all three seeds of the re-run after the final refinement change.
                        row = summarize(root / "guarded", case, seed, k)
                        if row["stage"] != "default" or row["added_s"] or row["proof"]:
                            raise ValueError(f"Unexpected search stage in {case}/{seed}")
                    elif row["chains"]:
                        variant = {"discrete": "ranked_discrete", "final": "ranked"}[label]
                        row = summarize(root / variant, case, seed, k)
                runs[label].append(row)
                audits.append(dict(case=case, seed=seed, version=label, **row))
        for aligned in zip(*runs.values(), strict=True):
            if len({r["fingerprint"] for r in aligned}) != 1:
                raise ValueError(f"Input mismatch for {case}")
            if any(r["proof"] == "disconnected" for r in aligned) and (
                    case in cases or any(r["feasible"] for r in aligned)):
                raise ValueError(f"Contradictory infeasibility proof for {case}")
        results[case] = {label: aggregate(rows) for label, rows in runs.items()}
    with (root / "paired.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(audits[0]))
        writer.writeheader()
        writer.writerows(audits)
    (root / "comparison.json").write_text(json.dumps(results, indent=2, allow_nan=False))
    return results


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--previous", type=Path, required=True)
    cli.add_argument("--reserve", nargs="*", default=[])
    args = cli.parse_args()
    results = compare(args.root, args.previous, args.reserve)
    missing = [r for name, r in results.items() if name not in CASES and not r["base"]["success"]]
    unsolved = [r for r in missing if not r["base"]["valid"] and not r["display"]["success"]]
    for name, group in [("missing", missing), ("unsolved", unsolved)]:
        rescued = sum(r["final"]["success"] >= 2 for r in group)
        print(name, len(group), "rescued", rescued)
    for label, r in results.items():
        a, b = r["base"], r["final"]
        if a["success"] > b["success"] or a["success"] and b["cost"] > a["cost"]:
            print("regression", label)
        if a["short"] > b["short"]:
            print("fewer short routes", label)


if __name__ == "__main__":
    main()
