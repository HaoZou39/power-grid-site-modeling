"""The standalone ZIP includes the local job runtime, never a working directory."""

import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import platform
import signal
import socket
import subprocess
import sys
import time
import zipfile

import pytest

from backend.app import software_update
from deploy.build_release import runtime_files, write_release
from experiments.routing_icing import EDITION_SHA256


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def files():
    return runtime_files(ROOT)


def test_runtime_files_include_lazy_jobs_and_only_fixed_resources(files):
    assert {
        "backend/app/main.py", "plugins/site_plugin.py", "plugins/routing_plugin.py",
        "experiments/launch_site_run.py", "experiments/launch_routing_run.py",
        "experiments/routing_three_mode_output.py", "experiments/site_report.py",
        "experiments/save_workspace.py", "experiments/routing_reevaluation.py",
        "experiments/coordinate_scene.py", "masking_pipeline/run.py", "masking_pipeline/segment.py",
        "masking_pipeline/osm_pbf.py", "masking_pipeline/semantic_fusion.py",
        "algorithms/routing/flow_matching/fm_steer_v3.pt",
        "algorithms/routing/pilot_reference/provenance.json", "config/default_config.json",
    } <= files.keys()
    assert {name for name in files if name.startswith("data/")} == {
        f"data/reference/{version}.geojson" for version in EDITION_SHA256
    }
    for version, digest in EDITION_SHA256.items():
        assert hashlib.sha256(files[f"data/reference/{version}.geojson"]).hexdigest() == digest
    forbidden = ("outputs/", "scenes/", "memory/", "masking_pipeline/data/", "tests/",
                 "diagnostics/", "validation_data/", "frontend/", "algorithms/vae_like_multihead/",
                 "experiments/benchmark", "experiments/migrate", "experiments/validate", "experiments/compare")
    assert not [p for p in files if p.startswith(forbidden) or "/tests/" in p or p == ".env"]


@pytest.fixture(scope="module")
def archive(files, tmp_path_factory):
    return write_release({**files, "web/index.html": b"<html></html>"}, "f" * 40,
                         tmp_path_factory.mktemp("release"), 1_700_000_000)


def test_zip_layout_and_checksum(archive):
    revision = "f" * 40
    assert archive.with_suffix(".sha256").read_text().strip() == (
        f"{hashlib.sha256(archive.read_bytes()).hexdigest()}  {archive.name}")
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert {n.split("/")[0] for n in z.namelist()} == {"PowerGrid"}
        assert z.read("PowerGrid/VERSION").decode().strip() == revision
        assert b"\r" not in z.read("PowerGrid/start.sh")
        assert z.getinfo("PowerGrid/start.sh").external_attr >> 16 & 0o111
        bat = z.read("PowerGrid/start.bat")
        assert bat.isascii() and b"\r\n" in bat and b"\n" not in bat.replace(b"\r\n", b"")
        assert all(not key.strip() for key in (
            line.partition("=")[2] for line in z.read("PowerGrid/.env.example").decode().splitlines()
            if line.startswith(("AGENT_API_KEY=", "UPDATE_PASSWORD="))))
        assert z.read("PowerGrid/使用说明.md").decode()
        prefix = "PowerGrid/third_party/libredwg/"
        for name in ("COPYING", "README.md", "libredwg-0.14.tar.xz", "windows-x64/dwg2dxf.exe",
                     "windows-x64/libredwg-0.dll", "linux-x64/dwg2dxf"):
            assert z.read(prefix + name) == (ROOT / "third_party/libredwg" / name).read_bytes()
        assert z.getinfo(prefix + "linux-x64/dwg2dxf").external_attr >> 16 & 0o111


def test_unpacked_dwg_converter_runs_offline(archive, tmp_path):
    if platform.system() not in {"Linux", "Windows"} or platform.machine().lower() not in {"x86_64", "amd64"}:
        pytest.skip("No native DWG bundle for this platform")
    folder = tmp_path / "独立 运行包"
    with zipfile.ZipFile(archive) as z:
        z.extractall(folder)
    env = {**os.environ, "PATH": "", "CAD_DWG_CONVERTER": "", "PYTHONPATH": ""}
    result = subprocess.run([
        sys.executable, "-c", "from data_tools.cad_tool import _bundled_dwg_converter\n"
        "import subprocess\nsubprocess.run([_bundled_dwg_converter(), '--version'], check=True)"
    ], cwd=folder / "PowerGrid", env=env, check=True, capture_output=True)
    assert b"dwg2dxf 0.14" in result.stdout + result.stderr


def test_extracted_runtime_without_checkout_or_scenes(archive, tmp_path):
    folder = tmp_path / "运行 包"
    with zipfile.ZipFile(archive) as z:
        z.extractall(folder)
    host = "127.0.0.1"
    with socket.socket() as sock:
        sock.bind((host, 0))
        port = sock.getsockname()[1]
    env = {k: os.environ[k] for k in ("PATH", "SystemRoot", "TMP", "TEMP", "HOME", "USERPROFILE") if k in os.environ}
    command = [sys.executable, "-I", "-X", "utf8", str(folder / "PowerGrid/launcher.py"),
               "--no-browser", "--port", str(port)]
    proc = subprocess.Popen(command, env=env, cwd=tmp_path)
    try:
        deadline = time.monotonic() + 30
        while True:
            conn = HTTPConnection(host, port, timeout=10)
            try:
                conn.request("GET", "/api/v1/scenes")
                break
            except ConnectionRefusedError:
                assert proc.poll() is None and time.monotonic() < deadline
                time.sleep(.1)
        scenes = json.loads(conn.getresponse().read())
        assert scenes and not any(scene["ready"] for scene in scenes)
        for path, status in [("/", 307), ("/index.html", 200), ("/api/v1/health", 200),
                             ("/launcher.py", 404), ("/.env.example", 404), ("/config/default_config.json", 404)]:
            conn.request("GET", path)
            response = conn.getresponse()
            response.read()
            assert response.status == status
        conn.close()
    finally:
        if os.name == "nt":
            proc.terminate()
        else:
            proc.send_signal(signal.SIGINT)
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise
    if os.name != "nt":
        assert proc.returncode == 0


def test_standalone_disables_updates_without_disabling_agent_settings(monkeypatch):
    monkeypatch.setenv("POWERGRID_STANDALONE", "1")
    monkeypatch.setenv("UPDATE_PASSWORD", "test-password")
    monkeypatch.setenv("SOURCE_REVISION", "abc1234")
    monkeypatch.setattr(software_update, "_git", lambda *_: pytest.fail("ZIP cannot call git"))
    assert not software_update.read_status()["configured"]
    with pytest.raises(software_update.UpdateRejected, match="运行包"):
        software_update.begin_update("test-password")
    software_update.verify_admin_password("test-password")
