import json

from masking_pipeline import bundle, osm, run


def test_osm_cache_reuses_only_equivalent_legacy_extraction(tmp_path):
    paths = {name: str(tmp_path / name) for name in ("cache_osm", "osm_preview", "cache_osm_summary")}
    for name in ("cache_osm", "osm_preview"):
        (tmp_path / name).write_bytes(b"test")
    summary = tmp_path / "cache_osm_summary"
    old_inputs = {"pbf": {"size": 20}, "road_buffer_m": 500}
    new_inputs = {**old_inputs, "extraction_version": osm.OSM_EXTRACTION_VERSION}
    summary.write_text(json.dumps({"extract_method": "osmium_extract_complete_ways"}))
    bundle.record_stage(str(tmp_path), "osm", old_inputs, list(paths.values()))
    assert not run._reuse_osm(str(tmp_path), True, new_inputs, paths)
    summary.write_text(json.dumps({"extract_method": "builtin_pbf_reader"}))
    assert run._reuse_osm(str(tmp_path), True, new_inputs, paths)
    assert bundle.load_manifest(str(tmp_path))["osm"]["params"] == new_inputs
    assert not run._reuse_osm(str(tmp_path), True, {**new_inputs, "road_buffer_m": 800}, paths)
