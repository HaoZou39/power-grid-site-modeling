# Local End-to-End Run Guide

This is the environment guide for people working on this repository. The recorded Windows verification later in this file is one successful machine, not a second setup procedure.

## Default Python environment

The only project interpreter is the Conda environment named `torch311`. `environment.yml` creates it with Python 3.11 and the research dependencies, including Shapely and PyProj. Pytest, experiment scripts, and the local API all use this environment:

```bash
conda run -n torch311 python -m pytest -q
```

The code reads and writes text files with Python's default encoding and expects it to be UTF-8, so `environment.yml` sets `PYTHONUTF8=1` in the environment. Pytest stops at startup when the default encoding is something else, such as GBK on a Chinese-locale Windows machine.

Do not run those commands with the base Conda interpreter (`python` or `python3` while the base environment is active). That interpreter does not have this repository's packages. `ModuleNotFoundError: No module named 'shapely'` means the command used the base interpreter. Activate `torch311`, or keep the `conda run -n torch311` prefix. Node.js commands for the decision map stay outside this environment.

## Standalone ZIP

From the repository root, use Node.js 22 or newer, npm and the project interpreter. Commit the release sources first. Build a trusted revision with:

```bash
conda run --no-capture-output -n torch311 python deploy/build_release.py --ref HEAD
```

The builder reads the Git snapshot, runs `npm ci` in a temporary directory and writes the ZIP, SHA-256 checksum and file inventory under `outputs/releases/`. The application runs from a writable extracted folder with `torch311`. Preparing or rebuilding the default Cangnan scene requires both regional water layers and their sidecars listed under [Build a scene from coordinates](#13-build-a-scene-from-coordinates), in addition to the four site inputs. Opening a complete, prepared scene does not rebuild it. The recipient needs neither Node nor Git. See the Chinese instructions in the ZIP for installation, scene inputs and optional dependencies. Run `bash start.sh` on Linux or `start.bat` on Windows. Use `--no-browser --port 18010` for a headless smoke test. Keep the application on loopback.

## Continuous tower placement

The default routing configuration uses Clarabel to adjust tower positions after an initial corridor search. New installations get the solver through the repository requirements. Rebuild the API and worker images after updating their requirements. For an existing local installation, update the same environment that runs the API and worker before starting new routing jobs.

```bash
conda run -n torch311 python -m pip install clarabel==0.11.1
conda run -n torch311 python -m pip check
conda run -n torch311 python -m pytest -q tests/test_safe_corridor.py tests/test_routing_outlet.py
```

Keep dependency resolution enabled so NumPy, SciPy and CFFI are installed. The `routing_safe_corridor` section of the default configuration selects `off`, `expanded`, `discrete` or `continuous`. Only continuous mode requires the solver. The independent precheck settings are `off`, `observe` and `stop`. Observe records evidence without early termination.

The automatic tower cut check and narrow outlet search use the same approved engineering constraints and shared recovery budget. The cut check uses the full map and records its evidence under `execution_details.initialization_recovery.feasibility_check`. An incomplete check returns an unknown outcome. A verified outlet can seed the existing discrete or continuous search. Its statistics are recorded in `initialization_recovery.safe_corridor.outlet`. Use `tests/test_routing_outlet.py` for deterministic coverage. For an archived case, use `experiments/replay_directional_recovery.py` with the original archive root, a new output path, case name and seed.

## Environment for collaborators

### CAD feasible zones

Git checkouts and standalone ZIPs include LibreDWG 0.14 for Windows x64 and
Linux x86-64 with glibc 2.34 or newer. Use **Settings → Software update** in
a Git deployment, or pull and restart the API. A standalone deployment needs
a fresh ZIP. Keep [the bundled files](../third_party/libredwg/README.md) together.
The API runs the converter locally without a network request. The browser needs
no CAD software. DXF files go directly to `ezdxf` in `torch311`.

Leave `CAD_DWG_CONVERTER` empty for automatic selection. The API checks its
own `PATH` first and then verifies and runs the matching bundled converter.
On other platforms, or to override discovery, set `CAD_DWG_CONVERTER` in the
service environment or repository-root `.env` to the absolute path of a working
`dwg2dxf` and restart the API after jobs finish. Clear stale overrides before
retrying. A missing or damaged bundled file requires restoring the complete
release. On Linux the converter must be on an executable filesystem.
An attachment can upload successfully before the API reads its geometry.

#### Install the converter on a Linux host

For a separate native build, use the account that runs the API.
On Debian or Ubuntu, install these build tools if needed.

```bash
sudo apt-get update
sudo apt-get install --no-install-recommends build-essential xz-utils
```

The following commands build the same release used in the container images. The
release and SHA-256 digest are pinned in [the Docker installer](../deploy/install_libredwg.sh).

```bash
(
  set -eu
  build_dir="$(mktemp -d)"
  trap 'rm -rf -- "$build_dir"' EXIT
  cp third_party/libredwg/libredwg-0.14.tar.xz "$build_dir/"
  cd "$build_dir"
  echo '62ebb73b984f865960f20ed26619ea5f8789d5e3fd088fa40a2598384da81275  libredwg-0.14.tar.xz' | sha256sum -c -
  tar -xf libredwg-0.14.tar.xz
  cd libredwg-0.14
  ./configure --disable-shared --disable-bindings
  make -j2
  install -d "$HOME/.local/bin"
  install -m 0755 programs/dwg2dxf "$HOME/.local/bin/dwg2dxf"
  "$HOME/.local/bin/dwg2dxf" --version
)
```

A successful install prints `dwg2dxf 0.14`.

#### Verify a Docker deployment

The API and worker Dockerfiles build and install the converter at
`/usr/local/bin/dwg2dxf`. Check both running containers from the repository root.

```bash
docker compose -f deploy/compose.yaml exec -T api /usr/local/bin/dwg2dxf --version
docker compose -f deploy/compose.yaml exec -T worker /usr/local/bin/dwg2dxf --version
```

If an older API image lacks the executable, wait for active jobs to finish, run
`docker compose -f deploy/compose.yaml up -d --build api`, and repeat the version
check. Use `worker` in that command to update the worker image.

#### Check the import through the API

Use a DWG attachment already saved in a scene. Substitute the scene ID below,
then use the attachment ID returned by the first request for `cad_id`. The native
API defaults to port 8010 and Compose exposes port 8000.

```bash
api=http://127.0.0.1:8010
scene=YOUR_SCENE_ID
curl --fail-with-body -sS "$api/api/v1/scenes/$scene/cad-files"
cad_id=YOUR_DWG_ATTACHMENT_ID
curl --fail-with-body -sS -X POST "$api/api/v1/scenes/$scene/cad-files/$cad_id/inspect"
```

HTTP 200 with a `layers` array confirms the running API can convert and parse the
drawing. In **File → Import data → CAD**, select the saved attachment and choose
**Generate feasible zone**. For a drawing with one geometry layer and closed
outlines, enter its source CRS from the drawing provider, generate the preview and
compare it with the original before applying it. A conversion warning can indicate
an incomplete boundary.

The actual closed outlines are clipped to the
study domain and appended to existing editable feasible zones; existing zones
and exclusions remain. Search uses the union of feasible zones together with all
normal land, farmland and setback constraints. Existing poses need reevaluation.
The imported zones follow the normal workspace lifecycle and are saved with a
case; the original attachment remains stored separately. Land-use products and
scene revision are unchanged. CAD coordinates are interpreted in the supplied
CRS; units, datum or position are never inferred from the file name or scene.

### Tools

- Git, to clone `https://github.com/HaoZou39/power-grid-site-modeling.git`
- Conda
- An NVIDIA GPU and compatible driver for CUDA research checks; guided search also supports CPU
- Node.js 22 or newer, and npm, for the decision map
- The raw files listed below, under `data/`

Guided search defaults to tensor evolution on CUDA and automatically uses the original NumPy evolution with CPU evaluation when CUDA is unavailable. The CUDA-specific modeling acceptance and other research entry points still require a GPU.

Set at most one positive distance in metres per routing task. `building_clearance_target_m` adds the clearance deficit as a fourth objective. `building_clearance_filter_m` screens all feasible candidates after a three-objective search, then verifies the refined representatives. Both default to `null`. CUDA evaluation of mapped buildings uses Triton from a compatible CUDA PyTorch installation. The CPU evaluators use NumPy or Numba.

## Python

Use the `torch311` environment from the section above. From the repository root, create it when it does not exist:

```bash
conda env create -f environment.yml
```

If `torch311` already exists, update it instead of creating a second environment:

```bash
conda env update -n torch311 -f environment.yml --prune
```

That file installs Python 3.11 and PyTorch 2.11.0 with CUDA 12.8. The other pip packages are listed in `requirements.txt`, including NumPy, SciPy, Numba, Matplotlib, Rasterio, PyProj, Shapely, Requests, Mercantile, Transformers, pytest, pycma, TensorBoard, FastAPI, and Uvicorn. Check that this interpreter can see a GPU:

```bash
conda run -n torch311 python -c "import torch; print(torch.__version__); print(torch.cuda.is_available()); print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else None)"
```

If `cuda_available` is `False`, guided search and CPU tests can continue; skip the CUDA-specific acceptance commands. Use the same interpreter for the API and tests so the project dependencies are available.

### Data files

These four inputs must be present in `data/`:

```text
苍南10m84_clip_1800m_10m_180x180_3857.tif
satellite_27.501662_120.194639_r0.90km_z18_crop_epsg3857.tif
satellite_27.501662_120.194639_r0.90km_z18_crop_epsg3857_routing_coarse_mask_downsampled.csv
osm_roads_27.501662_120.194639_r0.90km_wgs84.geojson
```

Those files are the prepared Cangnan inputs. To enable the preset Yongjia scene,
copy exactly four raw files into the following controlled paths. Long source
bundle names may be renamed while copying; no pipeline metadata or QA report is
required.

```text
data/sites/yongjia/satellite_ref.tif
data/sites/yongjia/landuse.csv
data/sites/yongjia/dem.tif
data/sites/yongjia/osm_roads.geojson
```

### Decision map

Start the API from the repository root:

```bash
conda run -n torch311 python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8010
```

In a second terminal, build and serve the shared decision map:

```bash
cd frontend
npm install
npm run build
npm run preview -- --port 5176 --strictPort
```

Use `npm run dev` for frontend development on a separate port when the shared map is running, for example `npm run dev -- --port 5177`. The shared map serves built assets. A connection interruption during a routing job resumes polling without reloading the document. Reloading the same tab reopens its routing scene and job.

Each optimization result's "收藏站址" button saves to the favorite collection.
The edit toolbar does not add or drag favorites. Favorites use
`outputs/user-state/favorites.sqlite3` by default. `FAVORITES_DB_PATH` overrides
the file; the default and relative environment paths resolve from the repository
root. Keep this file when restarting or updating the service. Page reloads and
API restarts retain favorites. Route favorites keep an independent copy of their engineering report in the same SQLite file. Its table gains a nullable column on startup, plus an "as existing line" switch that starts off for every favorite, including ones saved before the upgrade. Only switched-on favorites constrain routing and reevaluation. Keep the original experiment directories available when opening older geometry-only favorites for the first time so a matching report can be recovered. Separate machines have separate databases.
After pulling code or configuration changes, update the declared dependencies
and restart the API and frontend so the running code matches the configuration.

This also applies after a manual Git merge. Python keeps imported modules in
each running process; an API or Worker started before the merge can combine an
old cached module with newly imported code. For example, `cannot import name
'access_policy' from 'experiments.constraint_mask'` can occur even when the
function exists on disk and imports successfully in a new `torch311` process.
Check the service start time against the update, finish active jobs, and restart
the API and any separate Worker. Verify an actual pose evaluation or job after
the restart; the health endpoint only confirms that the server responds.

The same mismatch can raise `ModelingConfig.__init__() got an unexpected keyword
argument 'station_schemes'` during scene reconstruction: the running process
retains the old dataclass while reading the updated JSON. Keep the declared
configuration fields and restart the API and Worker together. Existing masking
inputs can be reused when retrying the failed scene build.

To restart the current checkout without pulling, run `./restart.sh --no-pull`.
It stops this repository's listeners on ports 8010 and 5176 and starts the API
and decision map again with the same health checks. It does not fetch, does not
roll back when the new processes fail, and does not write the update status
that the Settings tab reads. Changing branches or resetting local commits is not
required to repair a stale process. Restart a separate Worker yourself. When an
automation runner starts the services, use an independent process session so
the runner's exit does not terminate them.

To pull the current branch and restart both processes on that code:

```bash
./restart.sh
```

The script fast-forwards from the branch upstream first. If the pull fails, the listeners keep running. It then stops listeners on ports 8010 and 5176 only when their working directory is this repository, and starts the API with the `torch311` interpreter and the decision map again. A frontend dependency change in that pull runs `npm install` before the restart. Logs are `outputs/dev-servers/api.log` and `outputs/dev-servers/web.log`. In-memory jobs are cleared. Set `PYTHON` when the `torch311` interpreter is not the one Conda would select. Python environment changes in `environment.yml` are not applied by this script. The Settings tab button "软件更新" calls this same script. Set `UPDATE_PASSWORD` in the repo-root `.env`; the value stays on the server. A dirty worktree, a missing upstream, or an update already in progress is rejected and the current processes stay up. The started servers do not inherit the update lock, so the page sees the run as finished once the script exits. Stopping sends SIGTERM, waits up to 10 s for both ports to free, and only then sends SIGKILL. If the new processes do not pass the health checks, the script runs `git reset --hard` back to the pre-pull commit, reruns `npm install` when that pull had changed the frontend dependencies, and starts that code. After success or rollback the dialog offers a page reload. If no status for this run appears within 60 s and no update holds the lock, the dialog reports that the update never started; the reason is in `outputs/dev-servers/update.log`. The assistant cannot start an update.

`frontend/package.json` asks for Node.js 22 or newer. The shared map listens on port 5176 and forwards `/api` to `http://127.0.0.1:8010`, so colleagues open only the page. The proxy opens a new connection per request; reusing idle connections raced uvicorn's 5 s keep-alive close and returned an occasional 502. On this machine that address is `http://10.28.0.176:5176`. On another machine, use that machine's LAN address with port 5176. The same page on the server itself is `http://127.0.0.1:5176`.

The frontend image builds from the repository root. Its Dockerfile copies
`config/default_config.json` alongside the frontend sources so production
and local builds read the same project defaults.

The Vite development server watches the repository's sibling `config/` directory
so Git updates to `default_config.json` invalidate the JavaScript module served
to the browser. If an older running frontend still serves stale defaults after
a Git update, reload the frontend server and refresh the page.

Without `REDIS_URL`, the API keeps jobs in memory and runs them in a background thread. Set `DATABASE_URL=sqlite:///outputs/v0/jobs.db` when a local file-backed job store is needed.

The API and Worker select sequential Intel MKL threading before importing the
numerical stack. This avoids loading a second Intel OpenMP runtime when a
PyTorch build and a Conda MKL-backed NumPy/SciPy environment are used together.
Candidate-map artifacts use Matplotlib's non-interactive `Agg` backend so they
can be rendered safely by a background job.

#### Submit a partitioned search without the frontend

The backend registers `site.partitioned_guided_search` on the existing Jobs API.
Submit one job with 4 or 6 partitions and a worker cap. The optional
`search_bounds_m` value is `[x_min, y_min, x_max, y_max]` in scene-local meters;
omit it to search the full safe scene range.

```bash
curl -X POST http://127.0.0.1:8010/api/v1/jobs \
  -H "Content-Type: application/json" \
  -d '{"plugin_id":"site.partitioned_guided_search","config":{"experiment_name":"partitioned-demo","scene_name":"cangnan-utm-v2","partition_count":4,"max_parallel_tiles":2,"seed":123}}'
```

Poll `GET /api/v1/jobs/{job_id}` until the job is terminal, then read
`GET /api/v1/jobs/{job_id}/result`. The returned `data.experiment_id` identifies
the combined result under `GET /api/v1/experiments/{experiment_id}`. The result
uses the standard full-scene maps and solution CSVs, with additional
`partition_manifest.json` and `partitions.csv` provenance. The assistant does
not submit this batch plugin.

The map assistant reads `AGENT_BASE_URL`, `AGENT_MODEL`, and `AGENT_API_KEY` from the repo-root `.env` on every new chat. A process environment value that differs from `.env` wins for that key, and the settings page refuses to pretend a save changed it. Names and the confirm flow are in `markdown/AGENT_MODULE.md`. A missing value makes the assistant return 503. Do not commit `.env`. The assistant memory is `memory/MEMORY.md` under the repo root, or `AGENT_MEMORY_PATH`. The API creates it on first use; it stays on this machine and out of git.

On a native Windows deployment the in-app update runs `.\restart.ps1 -Pull` instead of `restart.sh`, with the same checks, rollback and status. A deployment inside WSL2 runs `restart.sh` as on Linux.

Both update scripts create `outputs/dev-servers/frontend-install.pending` before installing changed dependencies and remove it only after a successful install. If installation fails, the checkout stays at the pulled commit and the running services stay up. Correct the npm issue and retry the update. Even if the remote has no new commit, the scripts retry installation before stopping any service. The clean checkout and fast-forward checks still apply. This retry is part of the update command, separate from a manual restart without a pull. A PowerShell window restores its previous update variables after the child process exits, so the next update starts with the normal lock and pull checks.

### Checks before changing search code

```bash
conda run -n torch311 python -m pytest -q
cd frontend && npm run test:problem-snapshot
```

`experiments/validate_modeling.py` is the small CUDA modeling check. It reads `config/default_config.json`.

### Docker

The Compose stack in `deploy/compose.yaml` is a separate production-shaped layout. It uses PostgreSQL, Redis, and its own API port `8000`. Day-to-day work on the decision map uses the two commands above, not Compose.

## Deploy on a Windows GPU machine

When an administrator can enable WSL, run the decision map inside WSL2 with Ubuntu. It then uses the same `torch311` environment, ports 8010 and 5176, and `restart.sh` as a Linux server. Without administrator rights, run it as native Windows processes from the user's own Conda installation. Whenever a scene has water or existing power lines, the CUDA routing evaluator runs Triton kernels for the water setback and line crossings, with no CPU fallback. Linux PyTorch wheels include Triton. Native Windows needs the separately built `triton-windows` package. The Compose stack has no recorded end-to-end GPU run.

Both layouts clone `master` from GitHub and copy only the selected prepared scenes and the source machine's user state. Earlier result directories stay on the source machine.

### Transfer archive

The archive holds each selected scene directory with its catalog entry and raw source files, the shared `scenes/.power-lines/`, `outputs/user-state/favorites.sqlite3` (favorites, regions, and saved engineering and terrain settings), `memory/` and `.env`. Files tracked by Git are left out. Favorites and regions are stored per scene, so rows for scenes left behind stay hidden. `outputs/user-state/worker-compute.json` stays behind; the Worker rewrites it with the new machine's hardware.

Run this in the source checkout. `SCENES` holds directory names under `scenes/`. The favorites database uses WAL, so a running API can hold recent changes outside the main file; SQLite's backup copies a consistent snapshot. The staging directory is private because the archive contains `.env`.

```bash
SCENES="scene-id-1 scene-id-2"
stage=~/psm-transfer
(umask 077 && mkdir -p "$stage/db/outputs/user-state")
python3 - $SCENES > "$stage/paths.txt" <<'EOF'
import json, subprocess, sys
paths = ["scenes/.power-lines", "memory", ".env"]
for scene_id in sys.argv[1:]:
    paths += [f"scenes/{scene_id}", f"scenes/.catalog/{scene_id}.json"]
    paths += [p for p in json.load(open(f"scenes/{scene_id}/scene.json"))["source_files"].values() if not p.startswith("/")]
tracked = set(subprocess.run(["git", "ls-files", "--", *paths], capture_output=True, text=True, check=True).stdout.splitlines())
print("\n".join(p for p in paths if p not in tracked))
EOF
python3 - "$stage/db/outputs/user-state/favorites.sqlite3" <<'EOF'
import sqlite3, sys
target = sqlite3.connect(sys.argv[1])
sqlite3.connect("file:outputs/user-state/favorites.sqlite3?mode=ro", uri=True).backup(target)
target.execute("pragma journal_mode=delete")
target.close()
EOF
tar -cf "$stage/psm-transfer.tar" -T "$stage/paths.txt" -C "$stage/db" outputs/user-state/favorites.sqlite3
sha256sum "$stage/psm-transfer.tar"
```

Fetch `psm-transfer/psm-transfer.tar` from the source home directory with `scp`, compare its SHA-256 with the printed one, and extract it in the new checkout. Delete `~/psm-transfer` on the source afterwards.

### Through WSL2

Colleagues open `http://<Windows LAN address>:5176`. A scheduled task starts the services when Windows boots, without pulling.

#### Windows prerequisites

- Windows 11 22H2 or later, which mirrored networking needs.
- An NVIDIA Windows driver for CUDA 12.8 (R570 or newer). WSL uses this driver; do not install an NVIDIA driver inside Ubuntu.
- A solid-state drive with at least 100 GB free for the distribution. Its virtual disk holds the checkout, the environment, the scenes and every later result, and it only grows. The default location is on the system drive.

In an administrator PowerShell, install WSL and restart Windows if asked. Then install Ubuntu into a folder on that drive (`E:` below), and create the Linux user when Ubuntu opens. `--location` needs the Store version of WSL, which `wsl --update` installs.

```powershell
wsl --install --no-distribution
wsl --update
wsl --install -d Ubuntu-22.04 --location E:\WSL\Ubuntu-22.04
```

Create `%UserProfile%\.wslconfig`. WSL gets half of the physical memory by default; on a smaller machine add `memory=<physical memory minus about 8 GB>` under `[wsl2]`.

```ini
[wsl2]
networkingMode=mirrored
```

Apply it and open only the decision map port. Port 8010 stays local because the page forwards `/api`.

```powershell
wsl --shutdown
New-NetFirewallHyperVRule -Name PowerGridMap -DisplayName "Power grid decision map" -Direction Inbound -VMCreatorId '{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}' -Protocol TCP -LocalPorts 5176
New-NetFirewallRule -DisplayName "Power grid decision map" -Direction Inbound -Protocol TCP -LocalPort 5176 -Action Allow
```

#### Ubuntu tools

```bash
sudo apt-get update
sudo apt-get install -y git curl osmium-tool libarchive-tools
curl -fsSLO https://repo.anaconda.com/miniconda/Miniconda3-latest-Linux-x86_64.sh
bash Miniconda3-latest-Linux-x86_64.sh -b -p "$HOME/miniconda3"
"$HOME/miniconda3/bin/conda" init bash
curl -fsSL https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.3/install.sh | bash
```

Open a new Ubuntu terminal so Conda and nvm are on `PATH`:

```bash
nvm install 22
conda tos accept --override-channels --channel https://repo.anaconda.com/pkgs/main
conda tos accept --override-channels --channel https://repo.anaconda.com/pkgs/r
nvidia-smi
```

`nvidia-smi` must list the GPU. `osmium-tool` builds new coordinate scenes and `libarchive-tools` provides `bsdtar` for RAR road imports. DWG imports also need `dwg2dxf`; build it as in "Install the converter on a Linux host".

#### Code and environment

Keep the checkout in the Ubuntu file system. Paths under `/mnt/c` go through the Windows file-system bridge and slow down loading scene arrays.

```bash
mkdir -p ~/codes && cd ~/codes
git clone https://github.com/HaoZou39/power-grid-site-modeling.git
cd power-grid-site-modeling
git config core.hooksPath .githooks
conda env create -f environment.yml
conda run -n torch311 python -c "import torch, triton; print(torch.__version__, triton.__version__, torch.cuda.get_device_name(0))"
npm install --prefix frontend
```

The check prints `2.11.0+cu128`, the Triton version and the GPU name.

#### Scenes and user state

In the new checkout, after building the transfer archive on the source:

```bash
scp -P <ssh port> <user>@<source host>:psm-transfer/psm-transfer.tar /tmp/
sha256sum /tmp/psm-transfer.tar
tar -xf /tmp/psm-transfer.tar && rm /tmp/psm-transfer.tar
```

#### Start and check

```bash
PYTHON="$HOME/miniconda3/envs/torch311/bin/python" ./restart.sh --no-pull
conda run -n torch311 python -m pytest -q
```

Open `http://<Windows LAN address>:5176` from another computer. The scene list shows the copied scenes. Run one routing job on CUDA in a scene with water or power lines; it exercises the Triton kernels.

#### Start when Windows boots

Register the task in an administrator PowerShell as the Windows account that owns the Ubuntu distribution. Replace the Linux user name. The task runs whether or not anyone is signed in, so it asks for the Windows password.

```powershell
$command = 'cd ~/codes/power-grid-site-modeling && PYTHON=$HOME/miniconda3/envs/torch311/bin/python ./restart.sh --no-pull; exec sleep infinity'
$action = New-ScheduledTaskAction -Execute "wsl.exe" -Argument "-d Ubuntu-22.04 -u <linux user> -- bash -lc `"$command`""
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "PowerGridDecisionMap" -Action $action -Trigger (New-ScheduledTaskTrigger -AtStartup) -Settings $settings -User "$env:USERDOMAIN\$env:USERNAME" -Password (Read-Host "Windows password") -RunLevel Highest
```

`PYTHON` is explicit because a non-interactive login shell does not run the Conda block in `~/.bashrc`. `sleep infinity` keeps a Windows process attached; WSL can stop a distribution once none is attached, which would end the services. Restart Windows once and confirm the page opens before anyone signs in. Startup output is in `outputs/dev-servers/api.log` and `web.log`.

### Natively without administrator rights

Everything here runs as the signed-in user. The services start when that user signs in, not at boot. Colleagues open `http://<Windows LAN address>:5176`; `Get-NetIPAddress -AddressFamily IPv4` shows the address. This works when Windows Defender Firewall is off for the active network profile or allows inbound TCP 5176. `Get-NetFirewallProfile` shows the state, and adding an allow rule needs an administrator. Where the firewall is on, the first start shows a prompt for Python or Node.js; dismissing it keeps the page reachable only at `http://127.0.0.1:5176` on the machine itself.

#### Prerequisites

- Conda installed for the current user, Git, and Node.js 22 or newer on `PATH`. `conda install -n base -c conda-forge git` provides Git inside the base environment.
- A short checkout path such as `E:\psm`. Windows limits paths to 260 characters unless an administrator enables long paths, and scene caches and routing results reach about 230 characters below the checkout.
- Local scripts allowed for the user: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

Without Node.js, extract the official archive into a user folder and add it to the user `PATH`, then open a new PowerShell:

```powershell
$node = (Invoke-RestMethod https://nodejs.org/dist/index.json | Where-Object version -like "v22.*" | Select-Object -First 1).version
Invoke-WebRequest "https://nodejs.org/dist/$node/node-$node-win-x64.zip" -OutFile "$env:TEMP\node.zip" -UseBasicParsing
Expand-Archive "$env:TEMP\node.zip" "$env:LOCALAPPDATA\Programs" -Force
[Environment]::SetEnvironmentVariable("Path", "$env:LOCALAPPDATA\Programs\node-$node-win-x64;" + [Environment]::GetEnvironmentVariable("Path", "User"), "User")
```

#### Code and environment

```powershell
git clone https://github.com/HaoZou39/power-grid-site-modeling.git E:\psm
cd E:\psm
git config core.hooksPath .githooks
conda env create -f environment.yml
conda activate torch311
python -m pip install "triton-windows<3.7"
python -c "import sys, torch, triton; print(torch.__version__, triton.__version__, torch.cuda.device_count(), torch.cuda.get_device_name(0), sys.flags.utf8_mode)"
npm install --prefix frontend
```

The last value printed must be `1`. An environment created before `environment.yml` set `PYTHONUTF8` prints `0`; run `conda env config vars set -n torch311 PYTHONUTF8=1`, then `conda activate torch311` again. PyTorch 2.11 pairs with Triton 3.6. `triton-windows` 3.6 bundles the CUDA 12.8 toolchain and a C compiler. `ImportError: DLL load failed while importing libtriton` means the Visual C++ runtime is too old; `conda install -n torch311 -c conda-forge vc14_runtime` adds one to the environment. If `conda env create` reports unaccepted Terms of Service, run the two `conda tos accept` commands from "Ubuntu tools".

#### Scenes and user state

```powershell
scp -P <ssh port> <user>@<source host>:psm-transfer/psm-transfer.tar E:\psm-transfer.tar
(Get-FileHash E:\psm-transfer.tar -Algorithm SHA256).Hash
tar -xf E:\psm-transfer.tar -C E:\psm
Remove-Item E:\psm-transfer.tar
```

`Get-FileHash` prints the digest in upper case.

#### Start and check

```powershell
python -m pytest -q tests/test_routing_water_setback.py tests/test_routing_line_crossings.py tests/test_routing_building_clearance.py
.\restart.ps1
python -m pytest -q
```

The first command runs the Triton kernels on one and two GPUs. `restart.ps1` stops the API and decision map that it started from this checkout, builds the frontend, starts both in the background without a window and waits for the same health checks as `restart.sh`. Logs are `outputs\dev-servers\api.log` and `web.log`. It refuses to stop anything when another program holds port 8010 or 5176. It runs `-Python` or `PYTHON`, otherwise the `torch311` interpreter under `conda info --base`, and sets `PYTHONUTF8=1` itself because it does not activate the environment. Open `http://<Windows LAN address>:5176` from another computer and run one routing job on CUDA in a scene with water or power lines.

#### Update

```powershell
.\restart.ps1 -Pull
```

`-Pull` updates the way `./restart.sh` does. It fast-forwards the current branch, runs `npm install` when the pull changed the frontend dependencies, restarts, and returns to the pre-pull commit when the new processes fail the health checks. A dirty worktree, a missing upstream or an update already in progress is rejected, and the running services stay up. Python environment changes are not installed. The Settings tab button "软件更新" starts the same command after checking `UPDATE_PASSWORD` from `.env`, and passes the API's own interpreter as `PYTHON`. Its output is in `outputs\dev-servers\update.log`. When the script stops the old API, it skips its own process and the processes it started, so an update started from the page survives the restart. A restart or update holds `outputs\dev-servers\update.lock` open exclusively until the script ends, also when it runs inside an open PowerShell window, and the services it starts do not inherit the handle.

Git and npm must be on the user `PATH` without activating Conda, because the services started at sign-in run outside Conda. Check with `powershell -NoProfile -Command "Get-Command git, npm"`. The pull never asks for credentials, because an update started from the page has no window to show a sign-in dialog. If the remote needs a sign-in, run `git pull` once in a terminal so that Git Credential Manager stores it.

#### Start at sign-in

Run this once in the checkout after the first successful `.\restart.ps1`. It adds a shortcut to the user's Startup folder and writes each run's output to `outputs\dev-servers\restart.log`.

```powershell
$python = (conda info --base | Select-Object -Last 1).Trim() + "\envs\torch311\python.exe"
$link = (New-Object -ComObject WScript.Shell).CreateShortcut("$([Environment]::GetFolderPath('Startup'))\PowerGridDecisionMap.lnk")
$link.TargetPath = "powershell.exe"
$link.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command `"& '$PWD\restart.ps1' -Python '$python' *> '$PWD\outputs\dev-servers\restart.log'`""
$link.WorkingDirectory = "$PWD"
$link.Save()
```

Signing out stops the services; lock the screen instead.

## Recorded Windows verification

The notes below record one complete run on October 8, 2026. They are not required to start the decision map.

## 1. Verified machine and software

The successful run used:

- Windows 11 and PowerShell
- NVIDIA GeForce RTX 5060 Ti with 8 GB VRAM
- NVIDIA driver 610.47
- Conda 25.5.1
- Python 3.11.17
- PyTorch 2.11.0+cu128
- CUDA runtime reported by PyTorch: 12.8
- Rasterio 1.4.4
- PyProj 3.7.2
- Shapely 2.2.0
- SciPy 1.17.1
- pycma 4.5.0
- TensorBoard 2.21.0

Guided-search tasks resolve the device before loading scene tensors. Without CUDA they use NumPy evolution and CPU soft objectives/Adam; the requested population and iteration counts stay unchanged. Other CUDA research entry points keep their explicit device checks.

## 2. Run commands from the repository root

Open PowerShell and change to the cloned repository directory. All later paths are relative to this directory.

```powershell
Set-Location 'C:\path\to\the\repository'
```

Confirm that the four raw input files are present:

```powershell
Get-ChildItem .\data
```

Expected inputs:

```text
osm_roads_27.501662_120.194639_r0.90km_wgs84.geojson
satellite_27.501662_120.194639_r0.90km_z18_crop_epsg3857.tif
satellite_27.501662_120.194639_r0.90km_z18_crop_epsg3857_routing_coarse_mask_downsampled.csv
苍南10m84_clip_1800m_10m_180x180_3857.tif
```

## 3. Check Conda and the GPU

```powershell
conda --version
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader
```

The verified machine printed:

```text
conda 25.5.1
NVIDIA GeForce RTX 5060 Ti, 610.47, 8151 MiB
```

## 4. Create the Conda environment

Create the environment declared by the repository:

```powershell
conda env create -f environment.yml
```

This creates the `torch311` environment and installs PyTorch 2.11.0 with CUDA 12.8, NumPy, SciPy, Matplotlib, Rasterio, PyProj, Shapely, pytest, pycma, and TensorBoard.

The PyTorch wheel is large. In the verified run it downloaded approximately 2.8 GB and took about 13 minutes at the available network speed.

If `torch311` already exists, do not recreate it. Update it from the environment file:

```powershell
conda env update -n torch311 -f environment.yml --prune
```

## 5. Verify Python, CUDA, and the core dependencies

Run:

```powershell
conda run -n torch311 python -c "import sys, torch, rasterio, pyproj, shapely, scipy, cma, tensorboard; print('python', sys.version.split()[0]); print('torch', torch.__version__); print('cuda_build', torch.version.cuda); print('cuda_available', torch.cuda.is_available()); print('gpu', torch.cuda.get_device_name(0) if torch.cuda.is_available() else None); print('rasterio', rasterio.__version__); print('pyproj', pyproj.__version__); print('shapely', shapely.__version__); print('scipy', scipy.__version__); print('cma', cma.__version__); print('tensorboard', tensorboard.__version__)"
```

The verified output was:

```text
python 3.11.17
torch 2.11.0+cu128
cuda_build 12.8
cuda_available True
gpu NVIDIA GeForce RTX 5060 Ti
rasterio 1.4.4
pyproj 3.7.2
shapely 2.2.0
scipy 1.17.1
cma 4.5.0
tensorboard 2.21.0
```

Without CUDA, continue with guided search and CPU tests. The CUDA-only modeling and research commands still raise an explicit error.

## 6. Run the complete test suite

```powershell
conda run -n torch311 pytest -q
```

Verified result:

```text
The exact count depends on the checked-out test set. The command above is the
authoritative verification command; it includes both the modeling tests and
the v0 web-shell tests.
```

The tests cover data mapping, pose bounds, masks, soft objectives, hard metrics,
CMA-ES utilities, multi-start Adam components, VAE-like multi-head components,
figures, invalid inputs, CUDA behavior, plugin configuration schemas, API
transport, and the embedded worker flow. The CUDA-dependent tests require the
environment check above to report `cuda_available True`.

## 7. Run the end-to-end data and modeling validation

```powershell
conda run -n torch311 python experiments/validate_modeling.py
```

The default command reads `config/default_config.json` and uses the output directory stored in that configuration. To select the configuration and output directory explicitly, run:

```powershell
conda run -n torch311 python experiments/validate_modeling.py --config config/default_config.json --output-dir outputs/validate_modeling_custom
```

This command performs the following operations in order:

1. Loads `config/default_config.json`.
2. Validates the CUDA device.
3. Reads the 1 m land-use CSV and creates the obstacle mask.
4. Reprojects and bilinearly resamples the 10 m DEM to the 1 m primary grid.
5. Projects the WGS84 OSM roads into local grid coordinates, simplifies them, and builds the road Voronoi matrix.
6. Generates 64 deterministic demand points with seed 42.
7. Evaluates three sample poses with all four soft objectives.
8. Runs backpropagation and checks that the raw-pose gradients are finite CUDA tensors.
9. Computes hard DEM and obstacle metrics.
10. Writes the validation summary and all aligned data products.

The verified run took approximately 109 seconds and printed:

```text
{
  "torch": "2.11.0+cu128",
  "cuda_available": true,
  "cuda_version": "12.8",
  "device_count": 1,
  "device_name": "NVIDIA GeForce RTX 5060 Ti",
  "memory_allocated": 51856384,
  "max_memory_allocated": 75713536
}
validation outputs: outputs\validate_modeling
```

### Files produced by the modeling validation

The command writes to `outputs/validate_modeling`, as configured by `data.output_dir` in `config/default_config.json`.

| File                         | Meaning                                                                            |
| ---------------------------- | ---------------------------------------------------------------------------------- |
| `resolved_config.json`     | Fully resolved configuration used by the run.                                      |
| `landuse_1m.npy`           | `1800 x 1800` integer land-use grid.                                             |
| `landuse_1m.json`          | Land-use source, class mapping, resolution, and coordinate metadata.               |
| `obstacle_mask_1m.npy`     | `1800 x 1800` binary obstacle grid.                                              |
| `obstacle_mask_1m.json`    | Obstacle mapping and grid metadata.                                                |
| `dem_1m.npy`               | `1800 x 1800` aligned float32 DEM.                                               |
| `dem_1m.json`              | DEM source CRS, transforms, bounds, resampling method, and target shape.           |
| `road_segments_local.npy`  | 523 local road segments with shape `[523, 4]`.                                    |
| `road_segments_local.json` | Road projection and simplification metadata.                                       |
| `road_voronoi_1m.npy`      | `1800 x 1800` nearest-road-segment ID grid.                                      |
| `road_voronoi_1m.json`     | Road Voronoi metadata.                                                             |
| `demand_points.npy`        | 64 continuous local demand points with shape `[64, 2]`.                           |
| `demand_points.json`       | Demand seed, count, primary-grid shape, and coordinate convention.                 |
| `validation_summary.json`  | CUDA information, metadata, soft objectives, hard metrics, and raw-pose gradients. |

All six generated NPY products were loaded after the run. Their shapes were correct and every numeric value was finite.

### Validation CLI options

The validation entry point supports:

```text
--config CONFIG_PATH
--output-dir OUTPUT_DIRECTORY
```

Run `conda run -n torch311 python experiments/validate_modeling.py --help` to display the CLI help without starting validation. If `--output-dir` is omitted, the script uses `data.output_dir` from the selected config. Reusing an output directory overwrites files with matching names.

## 8. Run one complete CMA-ES experiment

The current `experiments/run_cma_es_region.py` wrapper always uses its default output directory and does not expose command-line arguments. To preserve existing CMA-ES outputs, the verified run called the already-parameterized Python `main` function directly and supplied a fresh output directory:

```powershell
conda run -n torch311 python -c "from algorithms.cma_es.cma_es_main import main; main('config/default_config.json', 'outputs/local_run_guide_cma_es')"
```

This was a complete default experiment, not a reduced smoke run. The default configuration used:

- 66 deterministic weight vectors from a three-objective simplex grid with step 0.1
- population size 8
- up to 40 CMA-ES iterations per weight vector
- one restart per weight vector
- 512 fixed normalization samples
- a `95`th-percentile normalization scale
- seed 123 for both normalization and CMA-ES

The command repeats the data preparation, computes one fixed normalization, runs CMA-ES for all 66 preferences, evaluates hard constraints, extracts the feasible Pareto front, and generates the figures.

The verified run took approximately 180 seconds and printed:

```text
CMA-ES outputs: outputs\local_run_guide_cma_es
```

### Verified CMA-ES result counts

`outputs/local_run_guide_cma_es/run_summary.json` contained:

```json
{
  "n_runs": 66,
  "n_solutions": 66,
  "n_feasible": 64,
  "n_pareto": 25,
  "no_feasible_solution": false
}
```

The CSV files were read back after the run:

- `runs.csv`: 66 data rows
- `solutions.csv`: 66 data rows
- `pareto_solutions.csv`: 25 data rows

### Files produced by the CMA-ES experiment

| File                                      | Meaning                                                                                                                |
| ----------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| `resolved_config.json`                  | Configuration used by this experiment.                                                                                 |
| `data_metadata.json`                    | Combined DEM, land-use, road, and demand metadata.                                                                     |
| `normalization.json`                    | Fixed ideal values, scales, percentile, sample count, and seed.                                                        |
| `runs.csv`                              | One summary row for each of the 66 preference runs.                                                                    |
| `solutions.csv`                         | One final candidate from each preference, including raw pose, decoded pose, objectives, hard metrics, and feasibility. |
| `pareto_solutions.csv`                  | The 25 hard-feasible nondominated solutions.                                                                           |
| `run_summary.json`                      | Run, solution, feasible, and Pareto counts.                                                                            |
| `dem_1m.npy` and `.json`              | Aligned DEM and metadata used by the experiment.                                                                       |
| `landuse_1m.npy` and `.json`          | Land-use grid and metadata.                                                                                            |
| `obstacle_mask_1m.npy` and `.json`    | Obstacle grid and metadata.                                                                                            |
| `road_segments_local.npy` and `.json` | Local road geometry and metadata.                                                                                      |
| `road_voronoi_1m.npy` and `.json`     | Road Voronoi grid and metadata.                                                                                        |
| `demand_points.npy` and `.json`       | Deterministic demand points and metadata.                                                                              |

Use a new directory name for each experiment if previous results must be preserved:

```powershell
conda run -n torch311 python -c "from algorithms.cma_es.cma_es_main import main; main('config/default_config.json', 'outputs/cmaes_experiment_002')"
```

## 9. Inspect the results

Print the CMA-ES run summary:

```powershell
Get-Content .\outputs\local_run_guide_cma_es\run_summary.json
```

Count CSV records:

```powershell
(Import-Csv .\outputs\local_run_guide_cma_es\runs.csv).Count
(Import-Csv .\outputs\local_run_guide_cma_es\solutions.csv).Count
(Import-Csv .\outputs\local_run_guide_cma_es\pareto_solutions.csv).Count
```

The run writes the CSV and JSON files above. It does not write candidate-map PNG files or `pareto_3d_interactive.html`.

## 10. Reproducibility and overwrite behavior

- Data and experiment parameters come from `config/default_config.json`.
- Demand generation uses seed 42.
- Normalization and CMA-ES use seed 123.
- The fixed objective order is `dem_soft`, `road_distance`, `demand_distance`.
- `obstacle_soft` is a search penalty, not a Pareto objective.
- Hard feasibility is defined only by `obstacle_hard_count == 0`.
- Reusing an output directory overwrites files with matching names. Use a new directory for a new experiment.
- `outputs/`, `.codegraph/`, and `.history/` are ignored. Running tests or experiments writes local files and does not by itself change `git status`.

## 11. Short verified command sequence

For a new machine, the complete verified sequence is:

```powershell
conda env create -f environment.yml
conda env update -n torch311 -f environment.yml
conda run -n torch311 python -c "import torch; print(torch.__version__); print(torch.cuda.is_available()); print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else None)"
conda run -n torch311 pytest -q
conda run -n torch311 python experiments/validate_modeling.py --config config/default_config.json --output-dir outputs/validate_modeling
conda run -n torch311 python -c "from algorithms.cma_es.cma_es_main import main; main('config/default_config.json', 'outputs/local_run_guide_cma_es')"
```

Successful completion means:

- all tests in the current checkout pass;
- `outputs/validate_modeling/validation_summary.json` exists;
- `outputs/local_run_guide_cma_es/run_summary.json` exists;
- the summary reports 66 runs and at least one feasible solution;
- the CSV, PNG, and HTML result files are present.

## 12. Run the v0.1 software shell

The v0.1 shell is a separate application surface around the research modules.
It exposes a FastAPI API, a React frontend, an explicit plugin registry, and a
background job boundary. The default local mode uses in-memory SQLite and an embedded
worker when `REDIS_URL` is not set.

Start the API and the decision map with the commands in "Environment for collaborators" above, or run `./restart.sh` from the repository root to fast-forward the current branch and start this checkout's listeners again. The Settings tab button runs that same script after `UPDATE_PASSWORD` is set. Use the `torch311` interpreter. Do not start the API with a different system Python.

Open `http://127.0.0.1:5176`. The page is the decision map. Use the Cangnan and
Yongjia buttons in the top toolbar to select a preset region. A prepared scene
can optimize immediately. For an unprepared preset scene, open the Home tab and click
`数据有效性检查`. That button rebuilds the scene that is currently open and fuses `masking_pipeline/data/regional/water_polygons.shp` and `water_lines.shp`, each with its `.shx`, `.dbf`, `.prj` and `.cpg` sidecars. Only polygon records with `fclass=water` are written; other polygon classes are skipped. Line widths are estimated during that rebuild. Original road and building cells stay unchanged. Opening a ready scene does not rebuild it. A new coordinate scene uses the `+ 新建场景` button beside the scene selector. A prepared scene can also use File → `导出优化场景 PNG…` to download the current map view or the full site extent; that export does not change the workspace. The existing Job API reports progress and errors. A successful
build writes the standard products under `scenes/<scene_id>/`, after which the
same `site.guided_search` flow is enabled. The objective list is in
`markdown/GUIDED_SEARCH.md`. Set `EXPERIMENT_OUTPUT_ROOT` when the API should read
a directory other than `outputs/`.

In the decision map's File tab, use `另存当前实验…` to name and save every
retained pose, including hidden poses. Deleted poses are excluded. The API
reevaluates the captured poses using the current scene and constraints, then
publishes a separate case under `EXPERIMENT_OUTPUT_ROOT`; the original experiment
is retained. Reopen it through `导入案例`. Repeated names create separate cases.
Saving is available after optimization and pose adjustment finish.

For the production-shaped local stack, use Docker Compose:

```powershell
docker compose -f deploy/compose.yaml up --build
```

This stack uses PostgreSQL and Redis and runs the API and Worker as separate
services. Both services mount the repository `data/` directory read-only at
`/app/data` and share the writable `scenes/` directory at `/app/scenes`, so a
scene rebuild and its road arrays are immediately visible to both containers.
The relative bind-mount paths are resolved from `deploy/` on Windows and Linux.
Docker Desktop is required for this command on Windows.

To rebuild only the prepared `cangnan-utm-v2` road bundle after changing the road
preprocessor, stop new readers, run the guarded road-only rebuild, and restart
the local services:

```powershell
docker compose -f deploy/compose.yaml -f deploy/compose.local.yaml stop api worker
D:\conda_envs\torch311\python.exe -c "from experiments.scene_store import rebuild_scene_roads; print(rebuild_scene_roads('cangnan-utm-v2'))"
docker compose -f deploy/compose.yaml -f deploy/compose.local.yaml up -d --build api worker
```

The rebuild builds and validates both arrays in a temporary directory, then
backs up the current road bundle under `outputs/scene-road-backups/` before
publishing them together with matching metadata. It does not
rewrite DEM, land-use, demand, or user land-use edits. Publication overwrites
the existing road files in place so Windows Docker bind mounts retain their
readable ACLs.

## 13. Build a scene from coordinates

The decision map can submit a center latitude, longitude, and square side
length. The job id is `site.build_scene`. The worker calls the vendored
pipeline in `masking_pipeline/` and then the existing scene reconstruction.
The contract, QA checks, and failure behavior are in
`markdown/DATA_MODULE_SUMMARY.md`.

Put these keys in the gitignored repo-root `.env`. Do not commit the files
they point at:

```text
MASKING_OUTPUT_ROOT=outputs/masking-sites
MASKING_HF_ENDPOINT=https://hf-mirror.com
MASKING_DEVICE=auto
HF_HOME=/absolute/path/huggingface
SCENE_ROOT=scenes
```

The regional OSM extract and DEM are in the repository:

- `masking_pipeline/data/regional/zhejiang-261020.osm.pbf`
- `masking_pipeline/data/regional/wenzhou.tif`
- `masking_pipeline/data/regional/water_polygons.shp` and its `.shx`, `.dbf`, `.prj`, `.cpg` sidecars
- `masking_pipeline/data/regional/water_lines.shp` and its `.shx`, `.dbf`, `.prj`, `.cpg` sidecars

The worker checks the target square against the configured DEM before downloading imagery. The default DEM covers Wenzhou. Set `MASKING_DEM_SOURCE` to a georeferenced DEM covering the entire site when building elsewhere. The Compose worker includes `osmium-tool`. On a local worker, check `osmium --version` in the same environment that launches the API. Install `osmium-tool` if needed or set `OSMIUM` to an existing executable. Workers without osmium use the built-in regional PBF reader. Set `MASKING_OSM_BACKEND=full` to compare fresh road extractions with that reader. The first segmentation
job downloads `mfaytin/mask2former-satellite` into `HF_HOME`. Later jobs reuse
that cache. `MASKING_DEVICE=auto` uses CUDA when the installed PyTorch can see
a GPU, and CPU otherwise. `MASKING_DEVICE=cpu` forces CPU. `MASKING_DEVICE=cuda`
fails when CUDA is absent.

Web builds publish the validated scene and its map layers before any optional
offline diagnostic images are generated. To generate those images afterwards,
use the source bundle directory printed by the build and its original build
parameters with `python -m masking_pipeline.run --step previews`. The
`--output-dir` value is the parent of `bundle/`, and `--radius-km` is the
download radius reported by the job. `MASKING_BUILD_ACCELERATION=0` restores
the full segmentation accumulators and inline diagnostics for a web build.
The build result includes `stage_timings_s` for direct comparisons.

An alternate versioned XYZ source can opt into cross-scene tile reuse with
`MASKING_IMAGERY_URL_TEMPLATE`, `MASKING_IMAGERY_VERSION` and
`MASKING_TILE_CACHE_ROOT`. Set the cache directory only for imagery the team
can retain across scenes. Default World Imagery uses the existing per-scene
GeoTIFF reuse. Update the version when the imagery changes. The cache directory
contains replaceable tile responses and can be cleared between builds.

Start the API with the research environment (`torch311` or another env that
has the `environment.yml` packages, including `rasterio`, `transformers`, and
`torch`). The slim `backend/requirements.txt` install can serve the API but
cannot run this job. Generated bundles go to `outputs/masking-sites/<site_id>/bundle/`.
The model-ready scene goes to `scenes/<site_id>/`. The four published names are
`{site_id}_satellite_epsg3857.tif`, `{site_id}_landuse.csv`, `{site_id}_dem.tif`,
and `{site_id}_osm_roads_wgs84.geojson`.

When moving a coordinate scene to another machine, copy both its prepared
`scenes/<site_id>/` directory and its four raw bundle files. The `source_files`
entries in `scene.json` use repository-root-relative paths for files inside the
repository; preserve that layout on the destination. External files keep their
absolute paths. Update old machine-specific entries explicitly to the copied
files, following `markdown/DATA_MODULE_SUMMARY.md`. Both `scenes/` and `outputs/`
are gitignored, so pulling GitHub updates does not transfer these generated
bundles. Prepared scene arrays alone support optimization, but rebuilding still
requires the four raw files.

For Compose, keep the API image on `backend/requirements.txt`. The worker image
installs `worker/requirements.txt`, including a CPU PyTorch wheel and
`osmium-tool` plus `libarchive-tools`. The image includes `masking_pipeline/data/regional/`.

```bash
docker compose -f deploy/compose.yaml up --build
```

The API and worker both mount `scenes/` and `outputs/`. A CUDA worker is a
separate image: replace the CPU torch wheel and set `MASKING_DEVICE=cuda` or
`auto`. This guide does not claim that a GPU end-to-end build has been run.

## External road-source trial

Use an existing prepared scene to try a purchased road Shapefile without its
original satellite GeoTIFF. The road import contract is in
`markdown/DATA_MODULE_SUMMARY.md`. Run from the repository root:

```bash
python -m experiments.import_road_shapefile \
  --scene cangnan-utm-v2 --source '温州市_gaode_road.rar' \
  --output-dir outputs/gaode-road-trial-cangnan \
  --provider gaode --buffer-m 500 \
  --exclude-class 在建道路 --exclude-class 天桥 \
  --exclude-class 地道 --exclude-class 其他线路
```

The output directory must be new. Inspect its `import_summary.json`,
`roads_wgs84.geojson`, road arrays, class counts and connectivity before applying.
The buffer and excluded classes are explicit trial choices, not hidden defaults.
When exclusions are requested, the Shapefile must contain the exact `class`
field. Other names such as `fclass` are rejected rather than silently ignored.
RAR inputs need `bsdtar` (libarchive); extracted SHP and ZIP inputs use the same
projection and road-building path. The source's `.prj` determines its CRS.

To publish an inspected trial while the scene has no active jobs:

```bash
python -c "from pathlib import Path; from experiments.import_road_shapefile import apply_road_preview; print(apply_road_preview(Path('scenes/cangnan-utm-v2'), Path('outputs/gaode-road-trial-cangnan'), Path('outputs/scene-road-backups')))"
```

Alternatively, add `--apply` to a fresh trial command to build and publish in one
run. Publication backs up the previous road bundle, rejects a changed scene or
road version, and attempts rollback if writing fails. DEM, land use,
demand and protected farmland stay in place. Reload the page afterward; the GIS
panel shows the road provider. Saved optimization results retain their original
metrics, so run a new search or reevaluate them to use the new road source.
The File → Import Data dialog accepts optional farmland ZIP and road ZIP/RAR
uploads, separately or together. Preview shows access-road overlap, kind counts
and candidate roads on the map. Confirmation updates only the uploaded items.
Imported road GeoJSON is retained inside the scene across full rebuilds. The
Restore OSM button uses that scene's registered original road file; a missing
original file is an explicit error.

If publication and rollback both fail, the scene stays blocked by
`.roads-rebuilding`. The error and marker identify the backup directory; restore
the complete bundle and its originally absent-file state before removing the
marker. Both road publication entry points share this behavior. The authoritative
recovery contract is in `markdown/DATA_MODULE_SUMMARY.md`.

## Guided-search backend selection

`guided_search.evolution_backend` in `config/default_config.json` defaults to `tensor`. Both guided-search plugins also accept `numpy` for CPU evolution with the original random stream and tie ordering. With CUDA available, NumPy evolution can use CUDA model evaluation. Without CUDA, both settings use NumPy evolution and CPU evaluation. Explicit `device: cpu` selects this mode on a GPU machine. `device: auto` prefers CUDA. The CPU evaluator sizes its batches using the station footprint and the configured batch limit.

The CPU path retains initial Adam guidance and all configured population and generation counts. `normalization.json` records the actual device and backend. The CPU timings in `markdown/EXPERIMENT_LOG.md` use one hardware thread per allocated physical core, with matching PyTorch and BLAS thread counts. Use the same allocation when comparing runs on a deployment machine. Prepared-scene checks are documented in `markdown/TESTING_STRATEGY.md`. CUDA timing experiments require a GPU.


The default scene id comes from `default_scene` in the project JSON. Its source files are the verified snapshot under `data/sites/cangnan-utm-v2/`; `SOURCES.json` records input hashes. `data.target_grid` explicitly supplies the WGS84 UTM CRS, affine transform and dimensions to both scene preparation and standalone algorithm/modeling entry points. Replacing raw input paths also requires an explicit matching target grid. The original DEM sampling interval is recorded independently of the 1 m working grid.

Legacy scenes can be archived outside the active scene root after their independent metric replacements pass validation. The selector lists the configured default and directories that actually exist, so removing a legacy directory does not recreate an empty preset entry. `experiments.migrate_metric_scene` requires the original imported farmland and road vectors for the expanded extent. Publication evidence and SQLite backups are stored under the chosen migration evidence directory. See `markdown/DATA_MODULE_SUMMARY.md` for the authoritative coordinate and retention rules.

## Transmission routing CLI

The map's top-level "选线" mode exposes the same task: choose a prepared metric scene, pick each fixed connection point on the map or enter its longitude/latitude, fill the required engineering inputs, and submit. It also supports separate no-tower and no-crossing regions, cancellation, three-objective comparison (new tower count, 3D length and crossing length), maximum turn and tower number and saved routing history. The route details flag vertical clearance for review when an existing line is crossed.

The `routing.nsga2` plugin uses the existing Jobs API. For each new search, explicitly set the planned `voltage_kv` (110 or 220). Choose `icing_return_period_years` (30, 50 or 100) for a new scene. The map panel reuses a valid voltage saved in the scene engineering panel, otherwise 110 kV, and reuses a valid period saved there, otherwise 30 years. Saving scene engineering parameters or submitting a routing job stores the current voltage with the other scene settings. Loading a historical case restores that case's engineering values and does not rewrite the scene's saved voltage. Later submissions can keep the current panel selection. The five tower prices and both horizontal clearances use the selected voltage profile. The frozen task includes the icing map version, full elevation table and voltage-specific tower cost multipliers. Edit shared defaults under Settings → Default parameters. Reference amounts in that editor use the default tower prices. Routing applies the saved multipliers to the actual scene prices. API and CLI submissions read the same persisted defaults. A routing task JSON must include `scene_name`, `experiment_name`, WGS84 `start` and `end` objects with `lng`/`lat`, `max_span_m`, `tower_radius_m`, and `max_turn_deg`. Road-control defaults and the optional nested `algorithm` configuration come from the default project configuration. Set `water_setback_m` to the required horizontal clearance from the edge of a new tower footprint to mapped water. Equality passes. At zero the footprint must still avoid water contact. Set `parallel_line_clearance_m` to the required horizontal separation between a new span and an existing overhead line. Set `parallel_line_angle_deg` to the largest undirected angle that counts as parallel. A zero distance disables this check. `no_tower_zones` and `no_cross_zones` are arrays of polygon rings in local metric coordinates.

```bash
rtk proxy conda run -n torch311 python -m experiments.launch_routing_run --config /path/to/routing-task.json --output-root outputs
```

The runner reads a prepared scene, copies independent input snapshots, searches on the resolved devices, checks published routes on CPU and atomically publishes CSV/JSON results. It never rebuilds a scene. The output includes all resolved parameters, input hashes, tower coordinates, per-span reports, and search-range expansion history. Clearance is not checked. For container builds without `.git`, set `SOURCE_REVISION` to record the source revision; a missing revision remains explicitly null.

Real-data acceptance is separate from unit tests:

```bash
rtk proxy conda run -n torch311 python -m experiments.validate_routing --config /path/to/routing-task.json --output-root outputs/validation/routing --repeat
```

Each acceptance directory contains `verified.json` and independent run folders. Search counts exclude the additional final validation/report pass; both are recorded. Snapshot, context, search/report times and evaluations per search second are written to the run summary. Source file hashes accompany the Git revision so local changes can be identified.

Routing execution options are declared in the project's routing JSON: evolution/evaluation backends, device list, `cpu_threads`, evaluation batch size, per-device GPU memory budget and the single-entry CPU context-cache budget (zero disables it). `cpu_threads` sets PyTorch intra-op threads, Numba, OpenMP, MKL and OpenBLAS for that job; PyTorch inter-op threads stay at 1. The pool changes once at the start of the job and is restored afterward. The UI default is the JSON value limited by the worker's available CPUs. A device saved on another machine can still be opened; a rerun has to select a device the worker reports. The first device hosts tensor evolution. Current defaults use the complete PILOT tensor evolution and tensor evaluation path on the first available worker GPU or on CPU for a CPU-only worker, with a research budget from the single default JSON. Reference evaluation, compiled CPU evaluation and standard NumPy evolution remain explicit options. Existing task JSONs receive defaults only for missing fields; saved values remain unchanged.

`algorithm.search_strategy` selects `standard` or `pilot_reference`. The project default is `pilot_reference` with the hybrid A*/RRT initialization, path variation, elite local search and conditional global injection enabled. PILOT supports NumPy evolution with `devices: ["cpu"]` and reference/compiled CPU evaluation, or tensor evolution together with tensor evaluation on an explicit CPU/CUDA device list. Selecting the strategy from the UI initially keeps the CPU reference settings; selecting tensor evolution also selects tensor evaluation, then choose CPU or one or more GPUs from the worker inventory. The device control lists the logical CPU count and each GPU index and model reported by `GET /api/v1/compute-inventory`. CPU and GPU cannot be selected together. Non-tensor PILOT execution stays on CPU. Initialization and fresh global seeds still use the existing CPU planners and compiled CPU evaluation; the evolution operators, geometry and selection use the first device and tensor evaluation can span both cards. CPU final validation remains mandatory. Saved task settings are preserved; the API rejects mixed PILOT NumPy/GPU or tensor/compiled-CPU configurations. Its nested `pilot` configuration comes from the same default JSON and is preserved in saved tasks. An empty enabled-mechanism list in legacy mode reproduces standard NumPy search. The RRT checkbox starts enabled with the project default and can remove only `rrt`, preserving other mechanisms. Switching back to standard clears the mechanism list. Saved tasks resolve newly added PILOT parameter defaults at the plugin boundary; the project default JSON must still contain every field. The implemented CPU components and their verification contract are defined in `markdown/PILOT_ROUTING_MIGRATION.md`.

If the initial population has no route meeting the task constraints and publication filters, CPU recovery first tries the ordinary grid search. Only a miss starts the whole-map corridor and tower-landing search. Configure its additional time and work limits under `routing_global_recovery` in `config/default_config.json`. The job summary records the selected stage and, for each tried corridor, how many sampled tower positions passed the building clearance filter. Evolution continues after an unsuccessful attempt.

Within the CPU reference strategy, `pilot.initialization_mode` selects legacy, seed pruning, a balanced initial population, or balanced initialization with reference-anchored tower-range probes (`legacy`, `pruned`, `balanced`, `bounded`), or the migrated multi-scale A*/RRT hybrid (`hybrid`). The UI also exposes the initialization evaluation cap as a population multiplier. Every full pruning/filling evaluation counts toward the unchanged total budget. Saved tasks retain the mode and explicit cap; missing historical modes resolve to legacy. Returning to standard clears the experimental mode. An empty mechanism list with a non-legacy mode is an explicit initialization control experiment, not a replay of standard search. No mode is a claim of improved quality; consult the experiment log for measured scope.

Endpoint preflight can complete a task with empty results and a recorded explanation. See the routing algorithm specification in `markdown/ALGORITHMS_MODULE_SUMMARY.md`. A task that passes preflight stops after `max_generations` complete iterations. Initialization is outside that count. One iteration evaluates `popsize` offspring and then runs any local search or global injection scheduled for that generation. Evaluation count is recorded and does not stop the run. Saved tasks that predate `max_generations` use `ceil(max_evaluations / popsize)` generations. The summary records `generation_count` and `initialization_evaluations`. Use "恢复当前算法默认参数" to adopt current algorithm defaults while preserving connection points, engineering constraints and regions.

Run repeatable performance and quality matrices with `python -m experiments.benchmark_routing --manifest /path/to/manifest.json --output-root /path/to/new-directory`. The manifest provides task paths, named cases with routing overrides, seeds, warmup/repeat counts and search-time checkpoints. The benchmark saves full compact candidate coordinates and scores, source hashes, runtime/memory records and a frozen best-known reference front. It is separate from published software artifacts; no conductor-clearance check or global-optimality claim is implied.

For several problems in the same scene, specify tasks as `{"id": "nanxi-100m", "config": "/path/to/task.json"}`. Each ID owns an independent result directory and reference front. Existing task-path strings continue to use the scene ID as the result directory.

A case may set `publish: true` to replay a complete task in its own publication directory after each search benchmark. The additional timing includes a new independent snapshot, context, full CPU report and streamed CSV/JSON output. Set that case's `context_cache_mib` override to zero when comparing cold end-to-end runs. The extra replay has its own recorded evaluation count and is not part of the measured search pass.

For the standard strategy on this workstation, the validated low-memory CUDA choice is `evolution_backend: tensor`, `evaluation_backend: compiled_cpu`, and `devices: ["cuda:0"]`. Select the device under the routing workspace's advanced parameters, or override the same fields in the task JSON. Population and evaluation counts remain explicit research choices. Tensor evaluation can use one or both CUDA devices; its measured benefit depends on scene and batch size.


## Routing research composition

`routing_search(problem, config, reporter=None)` remains the public search entry. Internal experiments can use `algorithms.routing.search.run_with_components` with an explicit `SearchComponents(initializer, driver)`. The native driver must match `config.evolution_backend`; NumPy and tensor variation remain separate implementations. Operator injection does not add Jobs fields or UI options, and changing evolution does not implicitly change seed filling.

See `markdown/ALGORITHMS_MODULE_SUMMARY.md` for the authoritative composition example and `markdown/TESTING_STRATEGY.md` for source-snapshot and real-matrix equivalence commands. Algorithm parameters still come from `config/default_config.json`; this refactor does not introduce new defaults.

Saved tensor PILOT jobs can use corridor and tower-count lookahead (CD-RL). To run it from a research task JSON, select `cd_rl` as the sole tower-count scheduler in `algorithm.pilot.enabled_mechanisms` and supply its profile in `algorithm.pilot.lookahead`. Use the default profile when comparing a run with the research implementation. Select the CPU or a CUDA device through the existing device field.

New tensor PILOT tasks enable contextual tower-count Q-learning by default. The advanced control **上下文塔数 Q-learning（CTX-QL）** can turn it off for ordinary PILOT searches. Restoring the current algorithm defaults turns it back on. An active FM search uses its built-in contextual tower-count scheduler. NumPy PILOT requests that omit the mechanism list inherit CPU-compatible defaults. The default task JSON already lists `ctx_ql` in `algorithm.pilot.enabled_mechanisms` and keeps `algorithm.pilot.contextual_q_learning` from the default algorithm settings. Saved tasks keep their own mechanism list. Select at most one of CTX-QL, CD-QL and CD-RL. The software stops after the configured generation count and separately reports evaluation counts.

New tensor PILOT searches from the map use automatic FM-Steer. Set its distance threshold with **FM 长线阈值（m）** in the advanced controls. Research tasks can select `off`, `auto` or `on` in the task JSON. A routing task JSON can set `algorithm.flow_matching` to `{"mode": "auto", "min_length_m": 7000}`. Other profile values use the current default JSON when absent. The threshold measures the straight-line distance between the two fixed endpoints in the scene's metric frame. Automatic mode requires CUDA on the first configured device and an alignable three-band reference GeoTIFF. Long routes qualify by endpoint distance. For short routes with confirmed building clusters, the snapshot prepares the imagery and the search loads the model only when it locates a supported conflict window. The run summary separates detected building conflicts, generated repairs and accepted feasible proposals. Always on accepts both CPU and CUDA tensor PILOT and requires the imagery. The run summary reports the selected path, reason, and model identity. The software bundles the frozen TETCI v3 checkpoint with the routing module.

When the full FM texture preflight exceeds the device memory budget, CUDA FM uses bounded native-resolution tiles. The run summary records the texture storage used by the rewrite and whether the aligned RGB scene cache was reused. The cache key includes the source imagery content and target grid. Each run saves an independent input snapshot.

The advanced routing controls offer **Quick run** and **Refinement**. The preset buttons write only `algorithm.max_generations`. Refinement uses the configured default and quick run uses a shorter budget for preliminary results. The saved generation count also works with the CLI.

Use a `torch311` worker with CUDA or add `deploy/compose.routing-cuda.yaml` after `deploy/compose.yaml` when deploying a CUDA worker with Docker. The overlay builds the worker with the same CUDA PyTorch version as the Conda environment and gives it access to NVIDIA GPUs. The host needs the NVIDIA Container Toolkit. Select `cuda:0` in the task to use automatic FM-Steer.

```bash
docker compose -f deploy/compose.yaml -f deploy/compose.routing-cuda.yaml up -d --build worker
```

[Docker Compose GPU access](https://docs.docker.com/compose/how-tos/gpu-support/)

## Full PILOT CPU experiment

The project default already uses the full PILOT component set. To prepare an explicit CPU reference task while preserving its engineering inputs, replace only its algorithm block using the sole default configuration:

```python
from dataclasses import asdict, replace
import json
from pathlib import Path
from config.project_config import load_default_config

task_path = Path("/path/to/routing-task.json")
task = json.loads(task_path.read_text())
base = load_default_config().routing
mechanisms = ["astar", "rrt", "nearby_crossover",
              "distinct_parents", "path_mutation", "shorten", "smooth",
              "elite_local_search", "global_injection", "population_dedup"]
config = replace(base, search_strategy="pilot_reference", evolution_backend="numpy",
                 evaluation_backend="compiled_cpu", devices=["cpu"],
                 pilot=replace(base.pilot, initialization_mode="hybrid",
                               enabled_mechanisms=mechanisms))
task["algorithm"] = asdict(config)
Path("/path/to/new-pilot-task.json").write_text(json.dumps(task, indent=2))
```

Run this new task with the routing CLI or Jobs API. This example selects the CPU reference execution explicitly; the same mechanism list is enabled by the project default tensor path. The UI supports hybrid initialization and displays all mechanisms retained from task history. Local/global internal trials share the total budget, so the actual number of generations is smaller than the simple budget/population upper bound. Production code never imports the frozen original source.

Correctness probes use `python -m experiments.validate_pilot_components --tasks ... --mechanisms ... --mode hybrid --seed ... --evaluations ... --output /path/to/new-directory --job`. They suppress quality computation and isolate Job publication. Completed experiments and final diagnosis artifacts are indexed only in `markdown/EXPERIMENT_LOG.md`.

## Import an existing power-line dataset

In the map, open **File → Import data → Shared power-line dataset** (文件 → 导入数据 → 共享电力线数据集). Choose a single polyline Shapefile ZIP, preview the counts and scene overlay, then confirm publication. To publish a revision, select the existing dataset before choosing the file. The GIS panel shows the scene intersections and nearby overhead lines. If several datasets contain overhead lines within range, the most recently published one applies automatically.

To exclude an imported line in one scene, click it on the map or select **Edit → Eraser** and click it. Choose **排除整条** for the complete source record, or choose **从此处选区段** and click the other end on the same continuous part. Check the highlighted geometry and click **确认排除**. New searches and reevaluations use the remaining geometry. Publishing a different version of the dataset restores its full geometry and the GIS panel reports any expired exclusions.

The API and worker must share `SCENE_ROOT`. Preserve its `.power-lines/` directory and each scene’s `power_line_exclusions.json` when moving or backing up the scene library. Each published version contains the original ZIP, metadata and a part-level spatial index. Opening a saved case shows the current shared layer. Each new search or route evaluation uses the applicable version at submission. If the dataset has changed, the existing route metrics are marked for reevaluation. Each archived calculation retains its original inputs for replay. Geometry and evaluation rules are documented in `markdown/DATA_MODULE_SUMMARY.md` and `markdown/MODELING_MODULE_SUMMARY.md`.

### Review building clusters before routing

In the routing workspace, open the building cluster preview at the top of the configuration panel. Use the building mask in GIS Layers and the satellite base to review proposed polygons. Select them on the map or in the list and confirm the selection to apply both span and tower-base exclusions. Confirm an empty selection to release the restrictions. Editing published scene data requires a fresh review if restrictions were active. The controls show the area, roof coverage and connected patch count for each candidate.
