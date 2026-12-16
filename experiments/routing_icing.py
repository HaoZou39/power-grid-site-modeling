"""Load the immutable offline planning region edition pinned by a task."""
from functools import lru_cache
import hashlib
import json
from pathlib import Path

from shapely import prepare
from shapely.geometry import shape

from modeling.routing.icing import IcingProfile


# Immutable editions allow an archived task to reject a replaced map asset.
EDITION_SHA256 = {"wenzhou-oujiang-v1": "9811ff999dc9f8490d3e31df35b8795d8195685ded2f096fc5d0ed3e8ab3163e"}


@lru_cache(maxsize=4)
def load_icing_regions(version):
    if version not in EDITION_SHA256:
        raise ValueError(f"不支持的覆冰分区图版 {version}")
    path = Path(__file__).resolve().parents[1] / "data" / "reference" / f"{version}.geojson"
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != EDITION_SHA256[version]:
        raise ValueError(f"覆冰图版 {version} 的文件指纹与归档不一致")
    data = json.loads(payload)
    regions = {f["properties"]["region"]: shape(f["geometry"]) for f in data["features"]}
    if data["version"] != version or set(regions) != {"south", "central"}:
        raise ValueError("覆冰分区底图与任务图版不一致")
    for geom in regions.values():
        prepare(geom)
    return regions


def task_icing_profile(task):
    if not task.engineering_rules_version:
        return None
    tables = {region: tuple(years[str(task.icing_return_period_years)])
              for region, years in task.icing_thresholds_m.items()}
    return IcingProfile(task.icing_map_version, task.icing_return_period_years,
                        load_icing_regions(task.icing_map_version), tables, task.icing_cost_multipliers)
