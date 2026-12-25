"""Build the local, data-free Windows/Linux runtime from a trusted Git revision."""

import argparse
import ast
import hashlib
from importlib.util import resolve_name
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory
from time import gmtime
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
PACKAGES = "agent algorithms backend config data_tools experiments figures masking_pipeline modeling plugins".split()
LINUX_DWG = "third_party/libredwg/linux-x64/dwg2dxf"
RESOURCES = (
    ".env.example", "environment.yml", "requirements.txt", "config/default_config.json",
    "algorithms/routing/flow_matching/fm_steer_v3.pt",
    "algorithms/routing/pilot_reference/provenance.json",
    "data/reference/wenzhou-oujiang-v1.geojson",
    LINUX_DWG, "third_party/libredwg/windows-x64/dwg2dxf.exe", "third_party/libredwg/windows-x64/libredwg-0.dll",
    "third_party/libredwg/COPYING", "third_party/libredwg/README.md", "third_party/libredwg/libredwg-0.14.tar.xz",
)
LAUNCHERS = ("launcher.py", "start.sh", "start.bat", "使用说明.md")
FRONTEND = ("frontend/src", "frontend/index.html", "frontend/package.json",
            "frontend/package-lock.json", "frontend/tsconfig.json", "frontend/vite.config.ts")


def python_files(root: Path):
    """Walk local imports, including function-local imports in plugins and workers."""
    # The vendored masking pipeline imports these siblings as top-level modules.
    pending = ["backend.app.main", "masking_pipeline.osm_pbf", "masking_pipeline.semantic_fusion"]
    seen = set()
    while pending:
        name = pending.pop()
        if name in seen or name.split(".")[0] not in PACKAGES:
            continue
        seen.add(name)
        package = name.rpartition(".")[0]
        if package:
            pending.append(package)
        path = root.joinpath(*name.split("."))
        if path.is_dir():
            package = name
            path = path / "__init__.py"
        else:
            path = path.with_suffix(".py")
        if not path.is_file():  # "from x import y" may refer to an attribute.
            continue
        yield path
        for node in ast.walk(ast.parse(path.read_bytes(), str(path))):
            if isinstance(node, ast.Import):
                pending.extend(item.name for item in node.names)
            elif isinstance(node, ast.ImportFrom):
                module = resolve_name("." * node.level + (node.module or ""), package)
                pending.append(module)
                pending.extend(f"{module}.{item.name}" for item in node.names if item.name != "*")


def runtime_files(root: Path) -> dict[str, bytes]:
    files = {path.relative_to(root).as_posix(): path.read_bytes() for path in python_files(root)}
    files.update({name: (root / name).read_bytes() for name in RESOURCES})
    for name in LAUNCHERS:
        text = (root / "deploy/standalone" / name).read_text(encoding="utf-8")
        if name.endswith(".bat"):
            text = text.replace("\n", "\r\n")
        files[name] = text.encode("utf-8")
    # The test runner and the VAE training dashboard have no local runtime consumers.
    requirements = files["requirements.txt"].decode().splitlines()
    files["requirements.txt"] = "".join(f"{r}\n" for r in requirements if r not in {"pytest", "tensorboard"}).encode()
    return files


def build_web(root: Path) -> dict[str, bytes]:
    frontend = root / "frontend"
    npm = shutil.which("npm")
    if not npm:
        raise RuntimeError("Building the frontend requires Node.js 22+ and npm")
    subprocess.run([npm, "ci", "--include=dev", "--no-audit", "--no-fund"], cwd=frontend, check=True)
    subprocess.run([npm, "run", "build", "--", "--mode", "standalone"], cwd=frontend, check=True)
    dist = frontend / "dist"
    files = {"web/index.html": (dist / "index.html").read_bytes()}
    for asset in (dist / "assets").iterdir():
        if asset.suffix not in {".js", ".css"}:
            raise ValueError(f"Review new frontend resource before packaging: {asset.name}")
        files[f"web/assets/{asset.name}"] = asset.read_bytes()
    return files


def write_release(files: dict[str, bytes], revision: str, dest: Path, timestamp: int) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    archive = dest / f"PowerGrid-SiteModeling-{revision[:12]}.zip"
    manifest = []
    with ZipFile(archive, "w") as bundle:
        for name, content in sorted({**files, "VERSION": (revision + "\n").encode()}.items()):
            info = ZipInfo(f"PowerGrid/{name}", gmtime(timestamp)[:6])
            info.create_system = 3
            info.external_attr = (0o100755 if name in {"start.sh", LINUX_DWG} else 0o100644) << 16
            bundle.writestr(info, content, compress_type=ZIP_DEFLATED, compresslevel=9)
            manifest.append(f"{hashlib.sha256(content).hexdigest()}  {len(content):9}  {info.filename}\n")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".sha256").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    (dest / "文件清单.txt").write_text(f"{archive.name}\nSHA-256  Bytes  Path\n" + "".join(manifest), encoding="utf-8")
    return archive


def build(revision: str, dest: Path) -> Path:
    paths = [*(f"{p}/*.py" for p in PACKAGES), *RESOURCES, *FRONTEND, "deploy/standalone"]
    snapshot = subprocess.check_output(["git", "archive", "--format=tar", revision, "--", *paths], cwd=ROOT)
    with TemporaryDirectory(prefix="powergrid-release-") as temporary:
        root = Path(temporary)
        with tarfile.open(fileobj=BytesIO(snapshot)) as source:
            source.extractall(root, filter="data")
            timestamp = int(source.getmember("environment.yml").mtime)
        files = runtime_files(root)
        files.update(build_web(root))
        return write_release(files, revision, dest, timestamp)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref", default="HEAD")
    parser.add_argument("--output", type=Path, default=ROOT / "outputs/releases")
    args = parser.parse_args()
    commit = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", args.ref + "^{commit}"], cwd=ROOT, text=True
    ).strip()
    print(build(commit, args.output))
