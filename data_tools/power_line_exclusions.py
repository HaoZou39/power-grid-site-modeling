"""Clip source polylines at original vertex/edge positions, without joining across cuts."""
from math import ceil, floor

import numpy as np
from shapely.geometry import LineString, box

from config.power_line_exclusions import PowerLineExclusion


def position_on_part(points, click):
    vertices = np.asarray(points, dtype=float)
    edges = np.diff(vertices, axis=0)
    squared = (edges * edges).sum(axis=1)
    fractions = np.clip(((click - vertices[:-1]) * edges).sum(axis=1) / squared, 0, 1)
    projected = vertices[:-1] + fractions[:, None] * edges
    index = int(np.argmin(((projected - click) ** 2).sum(axis=1)))
    return index + float(fractions[index])


def slice_part(points, start, end):
    def at(position):
        i = floor(position)
        f = position - i
        if not f:
            return points[i]
        a, b = points[i:i + 2]
        return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)

    return [at(start), *points[floor(start) + 1:ceil(end)], at(end)]


def merged_intervals(intervals):
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def add_rule(rules, new):
    same = [r for r in rules if (r.dataset_id, r.version, r.publication_order, r.record_id)
            == (new.dataset_id, new.version, new.publication_order, new.record_id)]
    if any(r.part is None for r in same):
        return rules
    replaced = same if new.part is None else [r for r in same if r.part == new.part]
    if new.part is None:
        additions = [new]
    else:
        additions = [new.model_copy(update={"interval": span}) for span in
                     merged_intervals([new.interval, *(r.interval for r in replaced)])]
    return sorted([*(r for r in rules if r not in replaced), *additions],
                  key=lambda r: (r.dataset_id, r.version, r.publication_order, r.record_id, r.part or 0, r.interval or ()))


def selection_rule(request, record, frame, publication_order):
    target = {**request.model_dump(include={"dataset_id", "version", "record_id"}), "publication_order": publication_order}
    if request.part is None:
        return PowerLineExclusion(**target)
    part = next((p for p in record["parts"] if p["number"] == request.part), None)
    if part is None:
        raise ValueError("请选择同一条连续的源分段")
    for x, y in request.points:
        if not (0 <= x <= frame["width"] and 0 <= y <= frame["height"]):
            raise ValueError("请选择当前场景内的线路位置")
    a, b = sorted(position_on_part(part["points"], point) for point in request.points)
    if b <= a or LineString(slice_part(part["points"], a, b)).length < 1e-6:
        raise ValueError("起点和终点须是线路上两个不同的位置")
    return PowerLineExclusion(**target, part=request.part, interval=(a, b))


def clipped_records(records, rules, frame, reach, *, preview=None):
    """Return remaining geometry, or just the currently visible geometry a new rule would remove."""
    if preview is None and not rules:
        return records
    by_record = {}
    for rule in rules:
        by_record.setdefault(rule.record_id, []).append(rule)
    domain = box(0, 0, frame["width"], frame["height"])
    result = []
    for record in records:
        identity = record["record_id"]
        if preview is not None and preview.record_id != identity:
            continue
        edits = by_record.get(identity, [])
        if any(rule.part is None for rule in edits):
            continue
        if not edits and preview is None:
            result.append(record)
            continue
        parts, inside = [], False
        for part in record["parts"]:
            if preview is not None and preview.part is not None and preview.part != part["number"]:
                continue
            points = part["points"]
            limit = len(points) - 1
            start, stop = preview.interval if preview is not None and preview.interval is not None else (0, limit)
            cuts = merged_intervals(r.interval for r in edits if r.part == part["number"])
            for left, right in [*cuts, (limit, limit)]:
                if left > limit or right > limit or stop > limit:
                    raise ValueError("排除区间超出原始线路")
                end = min(left, stop)
                if start < end:
                    retained = slice_part(points, start, end)
                    distance = domain.distance(LineString(retained))
                    if distance <= (reach if record["power"] == "line" else 0):
                        parts.append({**part, "points": retained})
                        inside |= distance == 0
                start = max(start, right)
                if start >= stop:
                    break
        if parts:
            result.append({**record, "inside": inside, "parts": parts})
    return result
