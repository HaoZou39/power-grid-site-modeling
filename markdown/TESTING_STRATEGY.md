# Testing Strategy

Pytest protects small deterministic domain contracts. Real-data studies, large matrices, GPU memory measurements and full research experiments belong in `experiments/validate_*.py` or the documented comparison scripts.

Run pytest and Python experiment commands in the Conda environment `torch311`. The base Conda interpreter is not a substitute. The command form is in `markdown/LOCAL_RUN_GUIDE.md` under "Default Python environment".

## Pytest responsibilities

For a full regression, run `pytest -q tests` and `pytest -q masking_pipeline/tests` as separate invocations. The default collection mode loads a module named `test_admin_boundaries` in each suite. A job submitted during a short scene preview must wait for the reader and recheck admission. A competing active job must still be rejected. The two-GPU routing regression reads the prepared `scenes/cangnan-utm-v2` arrays.

`tests/test_save_workspace.py` exercises ordinary and fast scenario saves with optional scene revisions. `tests/test_scene_compute.py` covers the stricter revision and pose-ID requirements when a review writes back to its source experiment. The route favorites browser fixture checks that draft publication completes before job submission and that a publication conflict blocks it.

1. Landuse class mapping to obstacles and metadata. Terrain preview checks must cover in-place land-use and DEM rewrites with identical file attributes. A land-use edit must keep reusable DEM features while a DEM edit must invalidate them.
2. Continuous 1 m poses, safe margins, partition bounds and footprints.
3. CPU and CUDA soft-objective forward/backward with finite gradients.
4. Hand-calculated hard terrain and obstacle metrics.
5. Explicit rejection of invalid shapes, devices, values and class IDs.
6. Road connectivity: connected, partially reachable and wholly unreachable gates, projection within a road segment, and prepared-scene regressions.
7. Road simplification: preserve shared nodes and junctions while keeping separate roads, nearby parallel lines and different-level crossings disconnected. Road-only publication must preserve other products and restore failures.
8. Building avoidance and road setback: reuse the haul-field road-cell definition. Union remote-sensing class 3 with OSM centerlines and expand by configurable `road_setback_m` (default 5 m; 0 forbids only the road cells) with a 1 m distance transform. A rotated footprint that covers any buffer cell is infeasible, together with landuse and drawn constraints. The candidate's gate and transport metrics stay unchanged.
9. Reports and searches must share field/mountain policies, building/water constraints, exclusions, feasible zones and origins. Cover explicit masks and complete/partial API constraint fields.
10. Haul-field route reconstruction: predecessor and gate-owner dtypes, exact metric agreement, contact/segment identity, the 5 cm terminal rule, report-cache invalidation and reachable/infeasible handling.
11. Landuse revisions: saved and deleted building patches change pose feasibility;
    unchanged road/farmland products must not suppress frontend reevaluation.
    Late responses from an older landuse revision cannot replace current metrics,
    and pending assistant snapshots omit stale objectives and feasibility.
12. Access barriers: ordinary-road cells shared with surface highways or ramps
    must use the same connector blocking check as gates. Cover origins present
    and absent, protected farmland, and passable surface above tunnels.
    Exercise short crossings between samples, corner and grid-line cases,
    ordinary land-use restrictions before the contact cell, and rerouting when
    a second gate remains available. Reverse a road whose projection lies on a
    grid line or creates an exact vertex crossing. A genuine near miss must
    remain distinct from an exact crossing in both directions. Check float32
    road inputs and the cell of the stored contact. Cache reuse preserves intrinsic gate
    validity separately from network reachability, including after disk reload
    and origin changes. Values and routes must match a fresh field exactly.
    Missing or incompatible gate-validity arrays rebuild.

Tests do not rebuild real scenes or read raw DEM files. Prepared Cangnan regression tests may read existing standard arrays and the fixed 40-pose CSV fixture; they skip when that scene is absent. Historical pose metrics are not treated as the current path-selection optimum. Job-output tests write only to pytest temporary directories. Formal experiment outputs remain outside pytest.

The autouse scene-root fixture isolates the scene registry, experiment output and
favorite database from the running application, including its worker lock.
Tests needing the historical Cangnan fixture use its explicit
path. Metric-migration tests cover original-vector requirements, source-version
changes, preservation of legacy bytes, geographic favorite copying, and cleanup
after a failed publication. Real migrations and Chromium acceptance remain
separate validations recorded in `markdown/EXPERIMENT_LOG.md`.

`tests/test_road_voronoi.py` checks CPU/NumPy/CUDA label equality on small
grids, pixel/segment chunk tails, fractional resolutions, shared endpoints,
cross-tile ties, invalid inputs, dependency/device fallback, and saved product
metadata. CUDA cases require CUDA and Triton; CPU cases always run.
Evolution-backend synthetic scenes provide explicit landuse classes consistent
with their obstacle masks, so the current road-setback context is exercised on
both CPU and CUDA.
They also verify actual CPU/GPU execution messages, distinguish NumPy evolution
with CUDA evaluation, check monotonic progress and the final-report phase, and
require the saved execution description to agree with the running messages.
`tests/test_guided_cpu_selection.py` compares the CPU selector with the scalar
implementation, including ordered survivors, crowding ties and equal violations.
`tests/test_hard_metrics.py` compares the search-time CPU violation count with
the reporting geometry for rotated sites, grid edges and overhangs.
`python -m experiments.compare_road_voronoi --output-dir outputs/road-voronoi-check --threads 64`
separately measures the original scene and complete 9000×9000 scaled/tiled
stress grids against the original CPU source. It reports first and warm calls,
full-grid mismatches and hashes, CUDA allocated/reserved peaks, cumulative
process RSS, and explicit synthetic-input provenance. Timing excludes disk I/O
and comparison but includes output allocation and device-to-host copies.

## Core checks

The road-distance tests use adjacent pixel centers, fractional positions,
single-row and single-column labels, both outer half cells and gradients on
CPU and CUDA. Demand sampling must retain the chosen buildable cell after
float32 rounding. Weighted distance and geometric median checks include
large finite weights, zero weights and an initial center on a demand point.
Site objectives reject misaligned grids for the requested objectives.

Routing checks cover axis-aligned clearance at the exact limit and its two
adjacent floating-point values. A float32 elevation raster must give the same
interpolated heights, line lengths and legacy icing prices in compiled and
reference evaluation.

Job tests inject cancellation immediately before a failure write during both
execution and startup recovery. The scene must become available on SQLite
and PostgreSQL. The site review hook uses the real snapshot parser for
incompatible records, failed archival and shared storage changes across tabs.
Pending policy or setback changes must hide prior metrics from the assistant.

The updater tests simulate two failed frontend installs followed by success
and an unchanged pull. Bash uses temporary local Git repositories. PowerShell
uses command doubles and a child shell to verify that the caller's environment
does not keep the restart phase. Neither test restarts live services.

Filtered-site roundtrip checks retain an edited pose's current display metrics,
full-precision values and feasibility independently of its original baseline.
Explicit reset must still restore the original pose and metrics; legacy snapshots
without a baseline remain readable. A missing or incomplete legacy baseline may
reuse current metrics only while its pose is unchanged. Empty or invalid current
coordinates reject the import, while missing original coordinates use the current
pose components. Routing Escape behavior is checked through
the interaction function instead of parsing the workspace component source.

Saved-case search checks cover case-insensitive name fragments, local date/month
prefixes, exact feasible counts (including zero and missing metadata), field changes,
clear/no-match states and importing the matched case. The ranking browser fixture
mounts the real history panel to exercise these interactions.
Site comparison checks match footprint colors to the shared chart palette, including
selected/manual/recommended schemes, clearing comparison, retained-map membership
and color priority in the actual map layer definitions. Filtered site export also
checks that the captured coordinate context reaches the shared exporter.

With Vite running on port 5178, run
`node tests/site_compare_browser.mjs "<Chromium executable>" http://127.0.0.1:5178`.
It uses real MapLibre/WebGL with a local blank basemap and reads canvas pixels for
cyan, pink and yellow compared schemes. It checks fresh maps, maps retaining old
paint/layout rules, no style setters when rules are unchanged, comparison removal
and filtering, including overlap with an ordinary selected footprint. The runner
uses an isolated temporary browser profile and real-time DevTools polling because
WebGL worker rendering cannot rely on virtual-time budgets.

The result-ranking browser fixture mounts the real site and routing results components with
sixty synthetic candidates. It checks all retained map members across pages,
three/two/zero retained results, and exclusion of selected/compared filtered items.
It verifies click-time snapshot isolation, CSV counts, restored rounds and gray rows,
and the mutually exclusive top-ten/all-candidate map controls. It checks File ribbon
action gating (range filters required), the shared save dialog/name suffix, and standard
CSV/JSON domain documents with an attached filter trace. Filtered PNG checks cover
the shared settings dialog, filename suffix, full retained geometry selection and
independence from top-ten map display; GIS rendering remains covered by scene-export checks.
Routing checks also keep distinct ranges, sort directions and map settings in the
filtered/Pareto views, verify that clearing one view leaves the other intact, save
each view's own candidate set, and reset both views when a new result arrives.
Selected and compared routes must occupy their sorted positions, stay on their own
pages, and never be inserted into a display mode that excludes them.
Switching between site and routing hides the inactive distribution portal and
preserves range values, rounds and map settings. Grid identity tests accept changed
revision metadata and JSON key order, while rejecting changed CRS, transform or dimensions.
It also checks the visible expanded histogram, dark-theme button contrast, stable slider position,
load order with active filters, and the site recorder’s edit, remove, reorder, undo and clear controls. Routing has undo and clear controls above the table. The two panel widths cover independent corridor filters, stable route numbers and restoration of the active view. Corridor detail keeps the title count as plain text, and the table "select all" and "top ten" map modes stay exclusive even when fewer than ten routes remain. With Vite running, use
`node tests/ranking_browser.mjs "<Chromium executable>" http://127.0.0.1:5176`
from `frontend/`. Each run uses and removes its own temporary browser profile.

Append `--routing-layout` to run the routing layout check without the fixture's
fixed panel sizes for historical results and for routes with both optional objectives.
It checks right-edge alignment on entry and view switches,
the initial 400 CSS-pixel detail width, title/table clipping, separate remembered
overview/detail widths, manual resizing, and alignment after a workspace resize.
The ranking fixture also restores and clears an archived turn-angle filter, and
round-trips inclusive crossing-count limits through a saved case.
`npm run test:routing` also checks that the comparison uses tortuosity rather than
turn angles and that the detail summary preserves the table's metric order and
existing-line/span information.

`tests/test_scene_cad_files.py` checks multipart CAD uploads, persisted byte equality,
same-name SHA-256 reuse, confirmed replacement, single-id deletion, active land-use
protection, file lists, invalid and oversized inputs, scene write
restrictions, safe storage paths, failed-publication cleanup and retention through
scene rebuilds. CAD uploads must leave model products and the scene revision
unchanged. Frontend import tests cover the CAD multipart body and input validation;
the production build checks the dialog and API integration. These checks use
synthetic file bytes and do not parse real drawings. `test_cad_tool.py` verifies
layer suggestions, transformed blocks, closed line networks, hatch holes, unknown
classes, invalid geometry/CRS and missing conversion tools with generated DXF
documents. `test_cad_landuse.py` verifies the complete inspect/preview/apply flow,
the unchanged field-policy semantics, manual-edit precedence, stale-preview
rejection, publication rollback and reprojection after scene reconstruction.

The same CAD tests also cover the current single-layer feasible-zone import:
true concave outlines, study-domain clipping, disconnected areas, preserved holes,
multi-layer rejection, visible preview pixels, one-use confirmation and stale
scene rejection. Confirmation must preserve land-use bytes and scene revision.
Preview-retention tests simulate a Windows GBK default and require UTF-8 CAD
receipts with Chinese layer names to remain readable across repeated previews.
CAD converter tests require concise Chinese warnings and actionable errors for
conversion, startup, timeout and parsing failures. Original diagnostic text stays
in server logs and must not appear in user-facing messages; structure warnings
must still tell the user that boundaries may be incomplete.
With no PATH entry, test selection and checksum validation of both x64
bundles, including the Windows DLL. Keep explicit overrides and installed
converters working. `tests/test_release.py` checks that the standalone ZIP
includes both platforms, the license and corresponding source, and runs the
native converter from an extracted path containing spaces and Chinese text.
Frontend import checks exercise appending CAD feasible zones while preserving
existing zones, exclusions and poses through the normal search/report form.

Scene adoption must copy mutable products independently. Hardlink regressions
publish and roll back a road bundle while verifying historical experiment bytes
remain unchanged. The link audit verifies independent, hashed snapshots before
detaching scene files. Kernel-lock tests use a separate process, kill the owner,
and verify exclusion and automatic release without PID-based stale detection.
Scene reconstruction and landuse edits share the publication lock; snapshot
reads release it before objective evaluation.

`tests/test_save_workspace.py` covers named manual saves with fresh objective
evaluation, retained hidden/manual/infeasible poses, independent same-name copies,
source preservation, display-name/path separation, validation, busy scenes,
scene changes during evaluation and cleanup after write/publication failures.
Frontend save tests check merged current edits and retained hidden poses, complete
reload and saved baselines. Browser acceptance must delete poses, save under a
custom name, reload the case and verify deleted IDs never return, including when
the last visible pose was deleted but hidden poses remain.

### 1. Landuse mapping

For classes `[[0,1,2],[3,4,5]]`, expect obstacle mask `[[0,1,1],[1,0,1]]`. Classes 0 (other) and 4 (mountain/natural) are buildable; classes 1 (field), 2 (building), 3 (road) and 5 (water) are obstacles. Require these meanings in metadata and reject unknown class IDs.

### 2. Pose and footprints

On a small grid, require `[B,3]` poses inside the safe center bounds and angles within `[-pi,pi]`. Soft grids and weights remain on the input device; hard indices are nonempty integer row/column pairs. Cover optional partition bounds, boundary contact and overhangs.

### 3. Soft objectives on CPU and CUDA

Use synthetic terrain, obstacles, roads and demand points. Every loss has shape `[B]`, is finite and stays on its input device. Backpropagation must produce finite raw-pose gradients on the same device. Mixed input devices must raise a clear error. Test CPU explicitly even when a GPU is available.

### 4. Hard metrics

Check DEM variance/range and obstacle count/ratio against small NumPy examples. These report metrics do not participate in backpropagation.

### 5. Invalid inputs

Reject inconsistent devices, wrong shapes, NaN/Inf, unknown landuse classes, negative or zero-total demand weights, and road Voronoi IDs outside the segment table. CPU tensors are supported and are not invalid inputs.

## Real-data validation

The CUDA modeling acceptance script remains explicit:

```bash
conda run -n torch311 python experiments/validate_modeling.py
```

It writes configuration, matrix shapes, CUDA memory, soft gradients and hard metrics to its output directory. Guided-search CPU fallback has a separate acceptance entry below.

## Standalone ZIP acceptance

Run `tests/test_release.py` and the software update tests. Build the intended revision and extract the ZIP outside the checkout into a writable path with spaces and non-ASCII characters. Check the digest and inventory, then start without Git, Node, a scene or a checkout on the Python path. Verify the local page, bundled assets, health, scene inventory, disabled updates, worker and browser interactions. Confirm the server cannot serve private files. Check missing dependencies and an occupied port. Supply temporary scene inputs separately and compare site and routing jobs, reevaluation, saved results and reloads against the same revision. Record the OS actually tested and any unverified platform in the acceptance report. Never publish test inputs or results in the ZIP.

## v0.1 software shell checks

Job lifecycle regressions cover cancellation acknowledgement, busy scenes while
cancelling, atomic claims under duplicate delivery, and restart recovery from a
persistent SQLite database. The local and Compose executors share an exclusive
worker lock. Public job serialization excludes historical traceback fields.
The lifecycle suite drops queue notifications and disconnects the queue while a
second database connection executes the accepted job. Both repository adapters
are checked for submission order and cancellation when a notification is missing.
Redis/PostgreSQL fault acceptance requires real temporary services; unavailable
services must be reported as unverified rather than silently counted as passed.

`tests/test_power_line_exclusions.py` confirms a scene exclusion after staging
starts and verifies the published map and routing pin. `tests/test_route_favorites.py`
injects interruptions on both sides of case publication, relocates the output
directory, and verifies recovery before deletion. `tests/test_routing_reevaluation.py`
checks mixed ownership in both submission orders. `tests/test_filter_cases.py`
rejects ranking changes after geometry binding and checks that validation of
individual corridors never serializes the full candidate catalog.

The web shell has a separate small deterministic pytest set in
`tests/test_v0_plugins.py` and `tests/test_v0_api.py`. It verifies the explicit
plugin registry, configuration rejection, job state and result persistence,
API transport, the local embedded worker, explicit registry injection, plugin
failure status persistence, schema defaults, and adding a second plugin without
changing the job service. These tests use SQLite and an in-memory queue; they do
not read real GIS inputs or require Docker.

Run the web-shell tests in the same `torch311` environment used by the
repository-wide command. The web dependencies are declared in
`requirements.txt`, included by `environment.yml`:

```bash
conda env update -n torch311 -f environment.yml
conda run -n torch311 pytest -q tests/test_v0_plugins.py tests/test_v0_api.py
```

The web shell also tests experiment catalog discovery, artifact URL serving,
path traversal rejection, and the shared experiment output writer. These tests
use temporary directories and synthetic arrays; they do not depend on the
tracked experiment outputs. `tests/test_auto_result_retention.py` uses its own
temporary output root to check the two-result quota, scene and problem-type
isolation, manual-case protection, in-use protection, and rejection of
incomplete, unknown, or out-of-root directories. It does not run an optimizer.

`tests/test_coordinate_scene.py` covers the coordinate-to-scene job with a
mocked pipeline and synthetic GeoTIFFs. It checks that uncovered target grids
fail before the first download, malformed road features produce a bundle error,
and rebuilding the same grid preserves its saved display title. The masking
pipeline tests exercise display-name-independent bundle identity and DEM
crops with missing or non-finite values. The scene publication test in
`tests/test_building_clusters.py` confirms that a rebuilt scene requires
review of its previously confirmed zones before another routing job can run.

`tests/test_scene_store.py` also verifies that source paths inside the repository
are saved relative to its root, survive moving the repository together with the
raw bundle, and rebuild correctly from a different working directory. External
absolute source paths retain their meaning. Missing raw inputs must fail before
publishing or modifying an existing scene; prepared arrays do not replace them.

Run these checks with:

```bash
conda run -n torch311 pytest -q tests/test_coordinate_scene.py tests/test_scene_store.py tests/test_v0_plugins.py tests/test_site_plugin_schema.py
```

`tests/test_road_import.py` covers external line sources on a synthetic prepared
grid without a reference GeoTIFF, explicit class exclusion, junction-preserving
simplification, ZIP extraction, preview isolation, non-road data preservation,
complete rollback after an interrupted road publication, and rejection of
stale grid/road versions. Failure injection covers both road publication entry
points: a second failure during rollback must preserve the read-blocking marker
and report a complete backup, including failures after some files were restored.
Successful rollback restores originally absent sidecars to absence. Incomplete
candidate bundles fail before backing up or modifying the published scene.
SHP and ZIP inputs with exclusions must reject a missing `class` field before
building candidates; the same schema remains valid without exclusions.
Road-building defaults are read from the project
configuration. Run it with the existing traffic and Voronoi checks:

```bash
conda run -n torch311 pytest -q tests/test_road_import.py tests/test_traffic_topology.py tests/test_road_voronoi.py tests/test_scene_store.py
```

Real imported-road comparisons belong in `outputs/` and the experiment log;
they report source CRS, class policy, topology, nearest-road checks and map
alignment separately. Agreement with OSM is not ground-truth accuracy.

`tests/test_partitioned_search.py` verifies deterministic 4/6-way rectangle
planning, safe bounds, bounded worker concurrency, shared-field global
rescoring, and merged partition provenance without loading a real scene or
starting CUDA searches. `tests/test_pose_and_masks_cuda.py` checks that the
optional pose bounds stay inside the scene-safe interval. Run the focused
checks with:

```bash
conda run -n torch311 pytest -q tests/test_partitioned_search.py tests/test_pose_and_masks_cuda.py tests/test_site_plugin_schema.py tests/test_v0_plugins.py
```

The frontend compile check is `npm run build` from `frontend/`. Docker Compose
checks require Docker Desktop and are separate from pytest.

The map gesture checks cover erasing an optimization footprint above underlying
landuse or regions while preserving favorite priority. Decision-map checks cover
single-solution removal from the diversity cache, selection and reference cleanup,
stale report rejection, and refusal during optimization or objective evaluation.
These checks run in `npm run test:problem-snapshot`. `frontend/src/map/site_size.test.mjs` checks that a pending station size does not resize, reevaluate, save, or export solutions already on the map, and that the displayed size changes only when a new search result is installed.

The site review persistence test in `tests/test_scene_compute.py` evaluates a moved pose and a separate subset on an isolated scene, then reads the source experiment's saved record through the API. The browser fixture `frontend/tests/site_review_browser.mjs` takes a Chromium executable and a Vite URL. It checks that another case’s pending job does not replace the open result, that moving one site after a zone edit submits only that site, and that the all-pending action, failure colors, single-site and batch retries, and export eligibility agree. The fixture checks that both modes place their transparent settings shortcut above the left panel and their location shortcut on the right. Closing the parameter panel returns focus to its shortcut. The fixture verifies that Ctrl+P, Command+P and Alt+P leave the routing panel closed and that plain P opens it. The API tests cover legacy named cases, scene mismatch rejection and persistence of a manual site’s original pose and metrics.

Coordinate checks use independent pyproj controls for northern and southern UTM
scenes, a zone boundary, and the legacy Web Mercator frame. Browser acceptance
verifies north-up cameras after loading, switching scenes, locating and exporting;
right-drag, two-finger twist and Shift+arrow keys must not rotate the map, while
normal panning and pinch zoom remain available. Export cleanup must preserve
the rotation restrictions. Isolated camera checks reuse captured scene and plugin
responses and fixed tiles; they make no writes to saved favorites or scene data.

### Scheme detail panels

Run `npm run test:scheme-panels` from `frontend/` for deterministic initial
placement and DOM observer regressions. These cover all displayed scheme
rectangles, the right results panel, placement outside the study area, a
702-scheme adaptive sizing and no-space fallback that avoids information panels, observer idle
stability and cleanup. The same command compiles the scheme connector and checks its endpoints, clipping, and workspace offsets.
The generic drag/resize checks remain in `test:problem-snapshot`.
Browser fixtures under `/tests/` use a Vite development server. When the shared map occupies port 5176, start `npm run dev -- --port 5177` from `frontend/` and pass its URL to the browser runner:

```bash
npm run test:scheme-panels-browser -- /path/to/chromium http://127.0.0.1:5177
```

This runs an isolated real-browser fixture.
It checks a nonzero workspace offset, initial placement with and without clear
space, delayed map projection and selected anchor, repeated clicks on the same
scheme, map dragging while details are open, and fresh placement after closing,
dragging the map and reopening. Each click waits for its own projection request.
Browser acceptance must additionally check the actual site and routing cards,
connector tracking, closing and mode switching;
the browser fixture uses synthetic obstacles rather than a real MapLibre scene.

### Favorite sites

Both map-picked sites and optimization results use the same favorite store and
CRUD API. `npm run test:favorites` covers creation without a search, duplicate
suppression, persistence reload, movement and rotation, rejected writes,
initial-load/write ordering, and stale responses after scene changes. Evaluation
checks require the full current constraints and the favorite's own dimensions,
objectives before the transport report, and rejection of obsolete responses.
The map gesture check covers selecting and dragging a different favorite in one
gesture. These checks also run in `npm run test:problem-snapshot`.

`tests/test_favorites_api.py` verifies SQLite reopening, scene isolation, both
creation payloads, pose evaluation through the search scorer, and a stable
default database path across working directories. Run it with
`pytest -q tests/test_favorites_api.py`. Use a temporary database and small
synthetic scene for evaluation; never modify a user's saved favorites. Browser
acceptance checks both entry points, movement, rotation, page reload, and an API
restart. A saved site outside an optimization feasible region remains a favorite
and is evaluated as infeasible under those constraints.

`tests/test_scene_regions.py` exercises all four scene-owned region types through FastAPI and file-backed SQLite. It covers independent clients, scene deletion and recreation, batch rollback, retry after deletion, exact undo across grid changes, job snapshots, local search windows and evaluation requests. The CAD tests cover manual and imported polygons in the same scene. The site-review and route-favorites browser fixtures reopen archived geometry against different current regions and inspect the submitted review.

The site-review browser runner also exercises the routing eraser on the full MapLibre workspace with isolated fixtures. It checks the disabled toolbar and preserved map navigation in all three tower-edit modes. After ending tower editing, it checks cancellation, deletion by ID, retries with the same operation ID, land-use overlap priority, sidebar deletion, and the site-region eraser. The map leaves deleted regions and their write counts unchanged after Ctrl/Command+Z, Y or Shift+Z. Run `node frontend/tests/site_review_browser.mjs "<Chromium executable>" http://127.0.0.1:<port> --routing-eraser` for this case alone. The runner polls the browser in real time so MapLibre workers can finish rendering before hit testing.

Run `node frontend/tests/landuse_browser.mjs "<Chromium executable>" http://127.0.0.1:<port>` against the same Vite instance to check land-use drafts in both modes. It saves one batch, reloads the page and checks the published patches in both workspaces. The shared runner waits for the fixture to report its result after the reload.

## Assistant checks

`tests/test_agent.py` uses a scripted model. It checks the edit-op contract,
the instruction cards, the loop guard, and the scoring rules of the
assistant evaluation. It never calls a real model. `tests/test_agent_memory.py`
checks the memory file format, memory changes, scene filtering, and the memory
routes. It points `AGENT_MEMORY_PATH` at a temporary file, so it never touches
`memory/MEMORY.md`. `tests/test_agent_analysis.py` checks the footprint
terrain summary on a synthetic grid, solution ranking with ties, the
`analyze_pose` result when the access report fails, the attached-solution
note and its 422 route, and the pose-objectives route with a stubbed scorer.
`tests/test_guided_search.py` checks on CUDA that rescoring the search's own
poses reproduces their rows, so moved schemes use the search's numbers. A 257-pose
regression crosses report microbatch boundaries and compares every field with a
single-batch report, both with and without a logistics origin. Form-adapter tests
read inherited batch defaults from the project configuration and separately
verify explicit overrides.
`tests/test_agent_preference.py` checks the shared
normalization (a flatness-first user must get the flattest scheme), skipping
history with other objectives, diversity, and the choice route against a
temporary file. `tests/test_agent_sync.py` fails when the assistant falls
behind the software: the tool table in `markdown/AGENT_MODULE.md` must match
the registry, the frontend objective keys must match `RANKED_OBJECTIVES`, and
evaluation cases may only expect registered tools.

`experiments/agent_eval.py` scores the configured model against
`experiments/agent_eval_cases.json` and writes to `outputs/agent_eval/`. It
needs network access and model credentials, so it stays out of pytest. Run it
after changing `agent/prompts.py`, `agent/loop.py`, or the model, and record
the result in `markdown/EXPERIMENT_LOG.md`. Case format and scoring are in
`markdown/AGENT_MODULE.md`.

## Origin-change cache checks

Compare reused fields with uncached builds for every grid cell and reconstructed route. Require exact equality for lengths, rise, gate ownership, reachability and predecessors. Cover both movement modes, multiple elevation weights, off-road origins, origin removal and disconnected road components. Cache hits must skip grid expansion; changes to scene inputs, constraints, movement mode or elevation weight must invalidate the cache. Corrupt settlement orders must be rejected and rebuilt. Include gate coordinates that flatten to the expected root but lie outside its row. Compare indexed access-road contacts with exhaustive projection for rounded-distance ties, reversed or point segments, and gates at or beyond the query boundary.

```bash
python -m experiments.validate_haul_origin_cache --reference-commit b54dcaf --output-dir outputs/validate-haul-origin-cache
python -m experiments.validate_haul_origin_cache --reference-commit b54dcaf --diagonal --output-dir outputs/validate-haul-origin-cache-diagonal
```

The reference revision supplies the remote weighted-Dijkstra builder. The validator compares every original field array, sampled continuous queries and complete routes, and records cold-build and cache-rebind times in `summary.json`. It uses a temporary cache and leaves the prepared scene unchanged. Its warm-up excludes one-time JIT compilation from timings. The former FIFO benchmark remains a historical experiment and does not establish the current speedup.

## Remote integration acceptance

Before publishing a selective integration, run the repository-wide pytest suite with CUDA, the frontend `test:problem-snapshot` script and `npm run build`. Compare prepared-scene fields against the current remote revision in both movement modes using the validator above. For the application check, submit a default guided-search job through the API on the prepared Cangnan scene, then an eight-neighbor job with an origin. Require complete artifact downloads, rescore every returned pose through `pose-objectives`, and compare every Pareto report with its CSV transport metrics. Use a separate checkout, scene cache and experiment output directory. Record completed results in `markdown/EXPERIMENT_LOG.md`.

## Population initialization

`tests/test_initialization.py` protects seed reproducibility, legacy Gaussian draws, the decoded uniform domain, and every pair of Taguchi factor levels, including the 10000-member design. The orthogonal design uses exactly `s*s` rows; non-square populations are rejected instead of truncating an array. CUDA guidance/search checks run all three methods on a tiny scene. Plugin and configuration tests protect initialization selection and its saved metadata. `tests/test_project_config.py` and `tests/test_site_plugin_schema.py` require every plugin form default and the assistant's stated population to equal `config/default_config.json`, and reject a JSON section with a missing or unknown parameter. Tests build small configurations with `replace(load_default_config().<section>, ...)` instead of literal defaults.

The CUDA search checks also compare every returned raw pose with the selected evolutionary endpoint, with and without partition bounds. Search output must not apply any post-evolution local refinement. The initial gradient guide remains covered separately.

Fast initialization checks use synthetic concave/disconnected feasible polygons, interior exclusions, an exclusion-only domain, small allowed regions, fractional partition bounds and an empty domain. Decode all initial centers and require zero forbidden cells, including after Adam guidance. Protect population size, seed reproducibility, area-weighted uniform sampling, explicit failure on an empty domain, and effective uniform selection for constrained Taguchi requests. These checks do not run evolution or benchmark final search quality; full-footprint and road reachability remain separate hard constraints. Historical three-method comparisons must reject domains that would replace the requested method with uniform sampling.

Run the prepared-scene comparison without opening a browser:

```bash
python -m experiments.compare_initialization --output-dir outputs/initialization_comparison_20261022
```

The comparison uses paired seeds and unchanged search/scene settings. It records input and source hashes, configuration, initial/guided/final CSVs and timing. The 100-member methods share an evaluation budget; the legacy 40-member arm has a smaller budget. HV and IGD+ use one common empirical reference and normalization across all runs. Spatial-cell counts are occupancy measures, not certified feasible-region coverage. This experiment stays outside pytest.

## Tensor NSGA-II checks

`tests/test_tensor_nsga2.py` compares constrained dominance, ranks, crowding and survivor selection against an independent scalar reference on CPU and CUDA. Fixtures include equal objectives, zero spans, complete chains, tradeoffs, feasible candidates and tied positive violations. The selection cutoff must send every tied candidate to ranking in its original order. Fixed random inputs check that batched tournaments, arithmetic crossover and Gaussian mutation preserve the operator definitions; repeated runs check the local torch generator. Ranking runs with both a tiny `TILE_PAIRS` and the default value, so the tiled dominance counts must give the same ranks as one full block.

`tests/test_search_guide.py::test_chunked_guidance_matches_one_batch` runs the Adam guide once with `guide_batch_size` equal to the population and once with a small block, and requires the same final raw poses. `tests/test_guided_batch_plan.py` checks the one-shot batch plan: footprint windows, simulated free memory, a hard failure when one candidate does not fit, CPU skipping the CUDA query, identical results across batch sizes, and the plan written back onto `resolved_config.json`.

`tests/test_host_memory.py` checks Windows `GlobalMemoryStatusEx` physical-memory
fields above 4 GiB, propagation of native query errors, Linux `MemAvailable`
and KiB-to-byte conversion, missing Linux fields, and a native host query.
These tests do not change batch budgets or allocate large scenes.

`tests/test_tensor_hard_metrics.py` compares device footprint violations with the report geometry for random rotations, obstacles, border contact, overhangs and completely outside poses. `tests/test_guided_search.py` compares batched objectives and violations with the full existing evaluator for both origin modes, demand settings and multiple batch sizes. `tests/test_tensor_haul.py` checks all cells and continuous offsets on a synthetic disconnected road network in both movement modes, including the 5 cm endpoint rule and origin restrictions. Existing guidance and partition tests continue to cover bounded searches.

Run the full CUDA pytest suite before accepting the change. Performance is a separate headless experiment:

```bash
python -m experiments.compare_tensor_nsga2 --baseline-ref 6740ce9 --output-dir outputs/tensor-nsga2-comparison --populations 100 400 1000 --seeds 123 456 789 1011 1213
```

The Git revision supplies only the previous search implementation; initialization, guidance, scene inputs, constraints and field are shared. Warm full-search timings include initialization, guidance, evolution and final reports. Record field construction, first calls and peak CUDA allocation separately. Compare feasible fronts using a shared empirical reference and record completed experiments in `markdown/EXPERIMENT_LOG.md`. A larger population is accepted as fitting the former time budget only when measured full-search timings support that claim.

## Selectable evolution backends and CPU fallback

`tests/test_evolution_backends.py` checks the `tensor` default, explicit `numpy`, unavailable CUDA, forced CPU, invalid selectors and device indices. The NumPy operator regression uses a fixed population from revision `6740ce9`. CPU searches cover all initializers, partition bounds, initial Adam guidance, exact rescoring, partition inheritance and a complete temporary job with normal CSV/figure artifacts. CPU/CUDA model checks share formulas and compare objective values.

Run the full suite on CUDA and a separate process with CUDA hidden:

```bash
pytest -q
CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=4 pytest -q tests/test_evolution_backends.py -k 'not test_cuda'
```

Use the prepared scene for full default-size acceptance:

```bash
python -m experiments.validate_evolution_backends --output-dir outputs/backend-validation-gpu
CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=4 python -m experiments.validate_evolution_backends --output-dir outputs/backend-validation-cpu
```

Both requests must complete on a CPU-only process using the NumPy backend, with identical outputs and exact report rescoring. On CUDA, both selected backends must run; `--reference-dir` may point to the earlier 100-population tensorization comparison for byte-level CSV regression. Runtime metadata records requested/effective backend and actual model device. Record completed acceptance runs in `markdown/EXPERIMENT_LOG.md`.

### Road kinds and unified data imports

`tests/test_road_kinds.py` checks classification priority, segment alignment,
access-only Voronoi labels with full-array IDs, explicit ordinary-road contacts,
highway transport, surface barriers, tunnels and building setbacks.
`tests/test_scene_data_import.py` covers all three upload combinations, stale
previews, joint rollback, failed rollback protection, retained provenance,
scene-specific OSM restoration, full rebuild retention and the multipart API.
The overlap check changes road kinds after an import to catch stale statistics.
Frontend tests cover evaluation keys and data versions, 200-pose batches,
manual baselines, deletion selection, diversity/PNG behavior and upload fields.
The card and eraser share one deletion handler. Its behavior checks cover busy
states, hidden-pose retention, selected/non-selected deletion, stale report
invalidation and clearing the final retained pose; gesture checks preserve
solution/favorite/landuse hit priority without requiring WebGL.
Real-scene migrations must back up the bundle and assert byte-identical segment
files before publishing. Sample Voronoi distances and gate contacts independently;
record screenshots and acceptance results in the experiment log. External model
evaluation is separate and requires authorization to send its cases and prompts.

## Worker fault acceptance

`python -m experiments.validate_job_recovery --output-dir <new-directory>` starts
isolated PostgreSQL and Redis containers on random localhost ports, checks both
repository adapters, kills a worker during a paused plugin, rejects a concurrent
worker, and verifies queued-job recovery. Containers and child processes are
removed even on failure. It never uses the deployment database. Docker images
must be available; the Docker Official Images public ECR mirror is used by this
entry. Logs and summary remain in the requested output directory.

## Building masks and validation entries

Setback tests cover ramps and surface highways with the same configured radius,
independent haul walkability, and a boundary-pose soft gradient that points away
from the road. Data and context parameters must come from the loaded JSON;
custom partition and overlay tests use a deliberately different highway radius.
DEM tests distinguish uncovered/missing data from valid zero elevation. Small
GeoTIFF/CSV/GeoJSON inputs exercise all three road validation entry points,
including CUDA gradients. CMA-ES rejects seed zero before starting a search.


The repair acceptance artifacts under `outputs/validation/` distinguish deterministic tests from actual service checks. `experiments/benchmark_pareto.py` compares 40,000 identical three-objective records against a chosen Git baseline in isolated processes on the same CPU. It verifies ordered front hashes, timing medians and peak RSS; performance thresholds do not belong in pytest. `experiments/validate_job_recovery.py --output-dir <new-directory>` runs the database contract on actual PostgreSQL and Redis and kills/restarts the actual Worker. Use an isolated directory and never point fault validation at a deployed database.

Browser acceptance uses a temporary pinned Playwright installation outside the repository, real Chromium, an isolated API/database and synthetic scene. Fixed background tiles remove external imagery latency while map geometry and API evaluation run normally. Recorded checks include multi-digit angle input, setback commits, retry after an injected request failure, Esc during dragging, stable report request keys and changed footprint pixels in downloaded PNGs. Nginx acceptance sends two valid 80 MiB ZIPs through the actual container and separately checks proxy and per-file limits.

## Routing contracts

`test_pilot_integration.py` checks empty-strategy NumPy replay, strict nested configuration, shared total and per-call phase budgets, private random streams, continuous path conversion and incremental geometry against complete route feasibility. The optional CPU strategy must preserve every coordinate/objective hash when all migrated mechanisms are disabled. Real three-problem replay, repeated seeds, published Jobs and browser checks remain separate experiments.

`test_pilot_rrt.py` compares extension/backtracking and rejected nearest-branch traces with the frozen original function under controlled random inputs. It also checks cancellation, exhausted target sampling, fixed endpoints on blocked land, legal water crossings, bounded real seed injection and saved parameter migration. RRT's actual tree successes and unique feasible seeds are reported independently from the existing A* fallback. Formal benefits use the preregistered initial-shape-diversity gate and shared-reference quality nonregression checks.

`test_pilot_initialization.py` covers opt-in processed seeds, a filled initial population with bounded RRT provenance, budget exhaustion with explicit evaluated-state reuse, expansion anchors that preserve existing long seeds, historical mode defaults, and rejection of deletions that increase crossing. Real comparisons separate preprocessing, filling, and anchored expansion; calibration trials do not count as the five-seed confirmation gate. Keep coordinate/objective prefix replay against frozen legacy results when changing the initialization interface.

`test_pilot_source.py` executes selected functions from hash-verified PILOT source snapshots with deterministic dependency and RNG bindings. It covers source identity, hand-calculated adaptive radii, constrained candidate acceptance, RRT goal-biased extension/backtracking and spatial crossover traces without importing the old application. Migration scope and per-round gates are defined in `markdown/PILOT_ROUTING_MIGRATION.md`.

`test_pilot_migration_metrics.py` checks independent geometric-diversity values, paired-seed gates, no-gain and regression rejection, and comparison of saved candidate artifacts. `experiments.compare_pilot_migration` validates engineering inputs, data hashes and evaluation budgets before constructing a joint reference front. Explicit protocols select the primary metric and all thresholds before candidate trials.

`test_routing_config.py`, `test_compute_resources.py`, `test_routing_context.py`, `test_routing_evaluator.py`, `test_routing_initialization.py` and `test_routing_search.py` use synthetic metric grids, analytic lengths and independent polygon intersections. `test_routing_config.py` also checks that a WGS84 round trip preserves the Lingjiang tower on the control-radius boundary and the four scene corners, while a real one-micrometre offset stays distinct. `test_compute_resources.py` checks the worker CPU and GPU inventory, the default thread count, rejection of an absent device or an illegal thread count, and that two successive jobs can use different thread pools. They cover fixed endpoints, full circular footprints, landuse/farmland rules, road-control unions, local turns, tower-range expansion, deterministic seeds and evaluation budgets.

`test_routing_navigation.py` checks a legal-tower graph whose edges may cross non-buildable land, including water crossings, detours around barriers wider than a span, forbidden-crossing polygons, fixed endpoints, cancellation and bounded scene traversal. Search tests cover initialization consuming the entire budget and partial final generations in both evolution backends. Real failure replays must preserve the saved connection points, engineering inputs and original evaluation budget before testing larger defaults; increasing the budget alone is not evidence that initialization was fixed.

`test_routing_plugin.py` and `test_routing_output.py` exercise the existing job service, strict schemas, scene-busy rejection, independent input snapshots, history roundtrips, cancellation and publication. `test_routing_water_setback.py` checks horizontal clearance at a water-cell face and corner across the reference, compiled and tensor evaluators, along with direct crossings, zero setback, and manual reevaluation with cached scene inputs. `test_routing_parallel_clearance.py` checks finite segment distances, local crossing angles, equality at both thresholds, and the same span decisions in search, batch evaluation and manual reports. Shared site schema and publication regressions run alongside them. Real routing runs and memory measurements belong to the later explicit validation entry, not pytest.

Building clearance tests in `tests/test_routing_building_clearance.py` compare the closed-cell oracle with CPU, CUDA and multi-device batches, including padding and empty routes. They also exercise Pareto selection, threshold-aware grouping, terrain movement, snapshot cache reuse and reopening a saved job. Real-scene comparisons use the same frozen inputs and seed for each threshold, measure the minimum tower-edge distance on the final displayed geometry and time the full job through publication.

Routing frontend contracts run with `npm --prefix frontend run test:routing`. They check coordinate entry, distinct region serialization, open existing-line polylines, resolved task roundtrips, budget-to-generation bounds, explicit algorithm-default restoration, scene/grid identity and map geometry without calling an optimizer. They also check that regular batch review uses the recorded filter catalog, and that a missing historical filter list keeps the current workspace routes instead of becoming an empty set. `test_existing_power_lines.py` checks that absent lines preserve all three routing objectives, tower rejection follows the centerline and tower radius, the crossing buffer changes only `crossing_3d_m`, and the reference, compiled and tensor evaluators agree. Existing gesture tests additionally verify routing clicks cannot erase site objects. Browser acceptance uses an isolated real API/Worker with a synthetic 400 m UTM scene and actual MapLibre rendering, then submits, verifies actual generation counts, reloads, reopens history and cancels another run.

`test_routing_context_cache.py` also keeps contexts and the raster cache alive
while renaming and deleting their snapshot directories. Cached and uncached
rasters must remain readable, read-only, and free of file-backed `np.memmap`
bases. This protects Windows publication and cancellation from retained file
handles. The same suite alternates landuse snapshots through the disk cache, checks that each building index uses the current landuse array, and rebuilds from the snapshot when a manifest or cache directory is unusable. `test_routing_output.py` checks successful publication and cancellation
preserving old results; JSON fixtures and assertions use explicit UTF-8.
`test_experiment_output_writer.py` verifies that a failed temporary-directory
cleanup records its own cause without replacing the original search error, and
that cleanup failures without an earlier error remain visible.

Browser recovery acceptance also restores an expired saved job ID: a temporary 503 must retry, then a real 404 must stop polling, clear only the matching saved job, unlock inputs/history and retain any displayed result. With a completed experiment ID and an expired job ID for the same scene, reload the page against a fresh API and verify the matching experiment is restored. Edit a tower, save the selection and reopen the case to check its new coordinates. Compare two saved routes on the same map and verify the selected route's per-span table.

`test_routing_agent.py` checks routing-mode isolation with a scripted model: no site evaluation, ranking or proposal tools are available, and server validation rejects site edits. `test_routing_output.py` also rejects a registered farmland layer whose mask is missing.

Run real-scene acceptance explicitly with `python -m experiments.validate_routing --config /path/to/task.json --output-root outputs/validation/routing --repeat`. It rechecks all feasible saved routes, verifies source hashes and independent snapshots, regenerates a selected FM-Steer RGB raster from the source GeoTIFF to verify its snapshot hash, optionally compares repeated route artifacts byte for byte, and reports peak RSS and timings. The FM imagery regression also replaces the reference GeoTIFF during alignment and corrupts cached pixels while preserving the file size and modification time. It checks that the first case stops publication and the second rebuilds the snapshot. The real-scene acceptance requires explicit connection points and engineering inputs; it never invents production endpoints.

### Routing acceleration

`test_routing_zone_index.py` compares tower and span decisions and route violation counts with the independent scalar evaluator. It exercises polygon holes, subpixel exclusions, closed boundaries, overlapping regions, centerlines without a distance field, small work tiles and consecutive tasks with different exclusions. The dual-device case compares candidate order and values in both device orders. For a timed release comparison, replay the same frozen task on the same device and compare ordered evaluation records at every generation, the full feasible front, saved tower coordinates and the building-clearance filter. Record solver time through final CPU validation and wall time through result publication separately.

The FM snapshot tests check independent cold and warm copies, recovery from a damaged cache entry, and changes to both the TIFF and its external mask. The road setback tests compare cell values across tile corners at and just below the exact Euclidean threshold.

Validate each acceleration independently against the NumPy/CPU reference before combining changes. Frozen objectives test dominance, ranks, crowding and stable selection; controlled operator inputs test variable tower counts and fixed endpoints. Compare every constraint and objective on exact grid boundaries, thin features, DEM nodata, polygons and masked padding. Feasibility must match; objective tolerance is atol=1e-8, rtol=1e-10. Recheck all published feasible routes on CPU.

Explicit benchmarks separate cold context preparation, warm execution, evolution, exact evaluation, archive, final validation and output. Synchronize CUDA timings and record per-device peak allocated/reserved memory. Performance thresholds belong to benchmark reports, not pytest. Large-budget quality uses fixed seeds, evaluation budgets and a frozen common reference; it never labels the best-known real-scene front globally optimal. Run single-device correctness before synchronous two-device evaluation.

`test_routing_metrics.py` checks hand-calculated IGD+/epsilon, an enumerated discrete routing front, and a repeated manifest run with frozen normalization and preserved source snapshots. `experiments.benchmark_routing` stores completed cases individually before assembling the final report; incomplete matrices are not logged as completed experiments. Candidate completion times support search-only time comparisons; publication and cold preparation are reported separately.

`test_routing_tuning.py` covers the calibration scoring in `experiments/tune_routing.py`: worst class ratio of mean IGD+, elimination when a run has no feasible front, skipped endpoint pairs where nobody is feasible, nested candidate overrides, and deterministic endpoint sampling. The timed calibration runs themselves are experiments, not pytest.

Benchmark tasks may be existing configuration-path strings or objects with `id` and `config`. Explicit task IDs must be unique directory components; use them to compare different engineering inputs in the same scene without overwriting artifacts.

`test_routing_multi_device.py` requires two real CUDA devices and checks ordered candidate parity, repeated search budgets and cooperative cancellation. The same routes must match on one GPU and on both device orders for the four objectives, every constraint violation, feasibility, candidate order, and tower coordinates and counts, including mixed tower counts, uneven shards, duplicate routes, repeated transfers, CTX-QL and tower-bound expansion. A 1536-by-24 generation run on `scenes/cangnan-utm-v2` checks that the formal search stays within the engineering constraints. The evaluation session must join device threads and release scene tensors on every exit path. Two-device speed is measured independently from correctness and is not assumed to beat compiled CPU evaluation.

`test_routing_tower_cache.py` checks bitwise equality with uncached reference results, complete slope reports, bounded eviction and unchanged fixed-seed trajectories. Large-budget reference validation and streamed output both expose batch checkpoints for cooperative cancellation; a cancelled overwrite must retain the previous complete experiment.

The first measured repeat has `reproduced: null` because no comparison exists yet; later measured repeats must match the first coordinate/objective hash. Five different seeds are independent quality trials, not five same-seed reproduction checks. Earlier benchmark artifacts used a true first-pass placeholder; interpret them using the saved repeat index and manifest.


## Routing connectivity and continuous placement

Run `tests/test_routing_outlet.py` and `tests/test_safe_corridor.py` in the standard environment with the default solver installed. Check disconnected regions, feasible positions between samples, budget exhaustion, cancellation, the recovery seed, continuous optimization and publication. A missing solver must fail the continuous-mode tests. Use the archived replay procedure in `markdown/LOCAL_RUN_GUIDE.md` to verify real cases.

## Routing corridor grouping

When dragging a tower in a focused corridor, convert the final mouse position to local metres using the map transform before the drag. The edited point must land within 1.5 screen pixels, with no automatic camera motion during the drag. Save the edited selection as an ordinary case, reopen it, and compare the stored and exported tower coordinates and evaluated metrics.

The frontend `npm run test:routing` checks deterministic robust point-to-path corridor grouping, local-detour tolerance, the six-group cap, large-input safety, versioned saved-group validation, overview-only density bands, padded corridor coverage of source towers, and distinct focused and muted map styles after global filtering. `tests/ranking_browser.mjs` checks that the corridor switcher remains visible and changes map focus for current and saved routing results at both widths. `tsc -b` checks the routing UI wiring; grouping runs only after result loading and does not change optimization, A5 output, or the saved route set.

## Behavior-preserving routing refactors

`tests/test_routing_refactor.py` tests Python-only initializer/operator/selection/range replacement, independent seed-fill and evolution dependencies, multi-trial evaluation reuse, global/phase limits, and core import boundaries. Existing search, PILOT, CPU/CUDA and two-device tests remain authoritative for their semantics.

Before editing, freeze a Git source archive and independent prepared-scene inputs. Run the same external capture tool against both source roots:

```bash
python experiments/validate_routing_refactor.py --source-root /path/to/frozen-source --output /path/to/before.json
python experiments/validate_routing_refactor.py --source-root "$PWD" --output /path/to/after.json
python -m experiments.validate_routing_refactor --before /path/to/before.json --after /path/to/after.json --output /path/to/comparison.json
```

The capture compares actual complete evaluation requests, selection identities, final NumPy/Python/Torch stream states, ordered archives, bounds, budget, generations and plugin schema. Compare the same backend and device; cross-backend numerical similarity is a different test. Timings and GPU peaks are recorded separately. The capture itself warms compilation before tracing and restores all instrumentation after each run.

Use matching `experiments.benchmark_routing` manifests for real-scene matrices, then compare their completed job directories with `--benchmark --before <old-matrix> --after <new-matrix>`. Coordinates, counts, scores, feasibility, Pareto order, evaluation indices and semantic JSON fields must match exactly. Candidate completion times, runtime/resource fields, code identity and isolated output paths may differ. Benchmark NPZ archives contain unique candidates and their first evaluation indices; the synthetic capture additionally retains repeated evaluation requests.

Measure runtime and peak memory separately with three alternating paired runs after warmup, without a concurrent experiment matrix. Investigate repeatable regressions above 10%; do not put timing gates in pytest. Run frontend routing assertions, TypeScript/build and an isolated real API/Worker browser test for inputs, defaults, history, reload, selection and cancellation. Keep missing archived-fixture failures explicit; do not manufacture a production experiment to make a test pass. Record final evidence only in `markdown/EXPERIMENT_LOG.md`.


## CPU PILOT component migration

`tests/test_pilot_components.py` compares frozen original neutral acceptance, metric radius scaling and private per-run streams. `experiments.validate_pilot_components` runs explicit frozen tasks with `report_quality: false`; no IGD/epsilon is calculated until all components pass correctness. The optional isolated real Jobs probe uses its own database/output. Its new routing submissions require an explicit planning voltage and icing return period. Historical algorithm-only tasks can still be replayed offline. Existing routing benchmarks retain quality reporting unless explicitly disabled.

The completed CPU component suite additionally covers frozen elite/global phase ordering, both private random streams, encoding acceptance loss, same-cell A* result/cache counters, exact duplicate rollback and continuous survival identities. The final software probe restores a full-component task through actual routing history, submits it through the UI, reloads it and cancels another run on an isolated API/Worker. The project default now uses the full PILOT configuration; tests still keep standard and component-removal cases explicit.

`tests/test_pilot_cost_search.py` compares local savings with full route prices at both ends and at interior towers. It covers blocked chords, a fixed bend with a movable neighbor, task-specific angular limits, WGS84 round trips, building clearance, terrain and ice rates, evaluation limits and preservation of the original search archive. For paired replays, keep the original straightening operator enabled on both sides and vary only `straighten_cost_search`. Compare the lowest displayed tower investment after the terrain pass, the three-dimensional length and crossing objectives, and the original sequence of evaluated geometries.

Full PILOT acceleration keeps the original CPU implementation as an oracle. In `tests/test_pilot_tensor_variation.py`, straightening a route alone or with longer routes must give the same tower positions and costs when the evaluation budget is sufficient. The true endpoint of each route stays fixed even when its index falls inside the batch padding. Setting the straightening probability to zero must leave the scalar and tensor random streams unchanged. `tests/test_pilot_tensor_runtime.py` checks native tensor evaluation, exact feasibility, individual violations, manual-region/boundary rechecks, poisoned padding, empty batches and shared-budget truncation. CPU and CUDA evaluation microbatch sizes must preserve results. Native device results are distinct from complete algorithm integration; the staged contract is in `markdown/PILOT_ROUTING_MIGRATION.md`.

`tests/test_pilot_tensor_driver.py` exercises complete PILOT tensor evolution on CPU, one CUDA device and two CUDA devices, including all enabled phases, repeated microbatch settings, initialization exhaustion, partial final budgets, dynamic elite quota recycling and rejection after encoding loss. It also checks CPU/CUDA cancellation cleanup and an isolated real Jobs/API publication with saved execution metadata. Boundary regressions preserve temporary endpoint resampling and apply injected repairs to expansion probes exactly once. Formal equal-budget quality and timing comparisons remain explicit experiments; their frozen protocol and results are recorded separately from pytest.

`tests/test_routing_population_screen.py` protects the optional run-wide phase caps, the Python-only fresh-candidate replacement, unchanged common seed coordinates, unique random fill, shared evaluation billing and the exclusion of final evolved routes from cached initialization priors. `experiments.screen_routing_population` is a small cached-prior quality screen, with its full protocol in `markdown/PILOT_ROUTING_MIGRATION.md`; its timings do not include historical planning work. These research controls do not change Jobs defaults or enable a new assistant capability.

Generation-controlled research runs must finish every requested generation and report `generation_limit`, with the evaluation guard still unused. Test both CPU and CUDA and preserve the default `evaluation_budget` mode. Do not infer a fixed generation count by multiplying evaluation budgets, or reuse an earlier run whose last generation may have been truncated.


## Pre-push integration review

Recovery compatibility tests must keep supported blocked/allowed inputs, dimensions, origin and hidden poses intact. Records using retired demand comparison or field-cost settings must retain their original input and fail explicitly before changing the workspace; they must not apply old metrics under normalized settings.

Coordinate ownership tests execute the actual delayed scene-refresh handler and
verify that a later workspace navigation invalidates it. Export tests activate a
different global frame and still require the source-bound coordinates and
bearing. Recovery tests cover a non-default scene, custom dimensions, policies,
origin, hidden poses and missing original coordinate metadata. Browser acceptance
must delay map-layer version confirmation and count both pose-objectives and
site-report requests after publication; both counts must remain zero. Also verify
that publishing a landuse draft from an explicit review or optimize action
continues that same action exactly once after the revision is confirmed. Use
PyProj independently to check real exported control points, within the six-decimal
geographic rounding tolerance. Restart acceptance must check the actual plugin
catalog and execute a review, after confirming the running service is idle.

Job completion regressions must commit the terminal status and run the polling
effect cleanup before releasing delayed metadata or catalog responses. Verify
that all returned poses appear automatically, prepare/build jobs refresh their
scene, and later navigation or a replacement job rejects old results. Delay a
farmland deletion across A-to-B and A-to-B-to-A switches; both success and error
callbacks must leave the new workspace unchanged. Browser acceptance must inspect
the displayed pose count and export, in addition to the successful API job status.

Completion reminders cover whole/local optimization success, failure and
cancellation, once per job. Verify granted notifications and page-title/audio
fallbacks, denied permissions, throwing notifications, and unavailable audio.
Permission and audio failures must not prevent submission or alter task results.
Browser acceptance observes a real completed job and verifies the reminder fires
after its results load, including fallback behavior when notifications are denied.

Scene computation tests in `tests/test_scene_compute.py` use event barriers to
verify that the published catalog responds while scene data is locked and that
constraint construction releases that lock. They cover complete input snapshots,
version conflicts, queued-job admission, and whole-task multi-batch evaluation
with cancellation. Frontend freshness tests cover road, farmland, frame and
revision changes without implicit re-evaluation. Browser acceptance uses isolated
API/Worker storage, imports a saved case and a real farmland ZIP, then checks
explicit review, hidden layers, reload recovery, cancellation and browsing while
scene modification is rejected. No production scene is changed by acceptance.

`npm --prefix frontend run test:problem-snapshot` includes scene-preview regressions.
They execute the actual scene-switch handler and preview effects extracted with
the TypeScript AST, and the actual PNG capture function with a controlled map and
canvas. They cover full-corner rectangle envelopes in rotated study frames,
hand-drawn rectangle request coordinates and local-refinement clipping at the
study boundary,
invalid dimensions and grid overflow, switch gates and reloads, continuous
dateline geometry, and exact preview visibility restoration on capture success
and failure. Browser acceptance additionally checks real MapLibre camera framing,
scene switching, and exported PNG pixels with a preview intersecting the image.

Frontend adapter tests use small synthetic artifacts in the test files; they must not require ignored experiment outputs. Routing initialization regressions cover CPU seed scoring, the hybrid-only generation-zero device expansion, seed versus final-population counts, and the initialization window sized by the seed target. Base-mask cache tests deliberately retain file size and mtime while changing landuse, roads or farmland, so content changes must invalidate the affected buffers. Full GPU regression includes single-device and synchronous two-device paths; sandbox restrictions must be distinguished from unavailable hardware.

Administrative-boundary checks cover complete relation assembly, missing nodes or
ways, holes, label placement, scene filtering and missing-resource API responses.
Browser export acceptance must start with no loaded boundary collection, pass the
export request's own GeoJSON, verify visible outlines and labels in the PNG, and
restore the workspace's hidden state. Scene deletion tests issue concurrent
requests: one succeeds, the other returns 404, and the API remains responsive.
Road class 3 must remain forbidden for buildings while allowing access paths;
search and report masks must agree, including when protected farmland overlaps.
Large internal PNG cropping and resizing must preserve pixel values and leave
Pillow's global image limit unchanged.

Run the independent masking pipeline tests from its directory with
`conda run -n torch311 python -m unittest discover -s tests -v`. They compare
row chunks with whole-image smoothing on CPU and CUDA, reject invalid classes
and chunk sizes, and include the existing explicit large-mask memory check.

`tests/test_filter_cases.py` exercises both domains through the API: all-page order and
precision, source-independent restoration, same-name immutable versions, shared domain artifact layouts, and rejection
of inconsistent counts, ordering, duplicate IDs/display numbers, mismatched data identity,
invalid bounds and empty candidates. An isolated subprocess checks that the snapshot
writer does not load modeling or PyTorch.

Routing workspace save checks cover selecting the recorded filtered-route IDs from the complete Pareto geometry file, preserving their order and routes absent from the old published set, and rejecting empty or invalid lists without fallback. Frontend checks keep all four ordinary file actions on that same list, check PNG geometry membership, match numeric CSV/JSON identifiers to the table, and preserve persisted numbers across reopening, sorting, view switches and restored snapshots. Backend cases retain the same numbers in routes.json and both CSV tables.

## Shared power-line imports

Run `tests/test_shared_power_lines.py` for ZIP validation, version conflicts, automatic selection by publication order, job admission from an older case, snapshot replay and ordinary case saves. The geometric fixtures cover an outside centerline, disconnected parts, duplicate contacts within one source record, zero-width buffers, voltage labels and cable-only scenes. Compare reference, compiled CPU and tensor evaluators on the same routes. Use the real archive separately to check catalog totals, scene hit counts and map inspection. Use `experiments.validate_routing --repeat` with a fixed task to compare the published routes byte for byte.

`tests/test_power_line_exclusions.py` uses multipart Shapefiles and two scenes to check whole-record and two-point exclusions, conflict handling, map geometry, obstacle evaluation and queued-job replay. It also republishes an updated ZIP and then the original bytes to check that expired rules stay inactive.

`tests/test_building_clusters.py` covers dense patches, isolated sheds, sparse chains, interior holes, barrier separation, non-divisible scene edges, stale review conflicts, pinned job geometry and exact span/tower checks. For a release, compare two real routing jobs with identical endpoints and search settings before and after confirming one candidate. Check every feasible route against the reviewed polygon and inspect the overlay on registered scene imagery.

## Saved workspace and PNG selection

`tests/test_filter_cases.py` validates complete candidate archives, independent corridor partitions, exact retained counts and ordering, and empty retained sets. `frontend/tests/saved_workspace_browser.tsx` exercises restore, corridor-specific filtering, CSV status columns, legacy snapshot migration, PNG layer choices and corridor colors, and right docking after manual movement and view changes. The fixture selects each corridor by number and checks the active heading before applying or verifying its filters. With Vite running, use `node tests/saved_workspace_browser.mjs "<Chromium executable>" http://127.0.0.1:<port>` from `frontend/`.

## Route favorites

`tests/test_route_favorites.py` protects API persistence, duplicate creation, scene isolation, invalid geometry, read-only scenes, snapshot replacement after deletion, and equality with manually drawn existing-line evaluation. It also checks that favorites stay out of the existing-line snapshot until their "as existing line" switch is on, that favorites in an older database come up switched off, and that switching is refused on a read-only scene. Route favorites never enter candidate collections; clearing candidates retains their independent state. Browser regression coverage lives in `frontend/tests/route_favorites_browser.tsx`, including the original detail-card action: save, two-step removal, cancel, failed removal retention, and restoring the save action without opening a separate popup. The same controller test restores a moved tower on an infeasible route, checks that the returned report clears the pending state for the original geometry, and verifies that other routes keep their review status.

Reference-only routing results require exact CPU diagnostics, a separate payload and zero published candidates. Cover mixed conflicts, geometry rejection, fixed checkpoints, empty results, cancellation, closing a gap under the original rules, and the case where a display filter alone removed the result. The map must identify diagnostic towers and spans separately from interactive route features.

For checkpoint searches, compare the phase total with the number of segment and whole-route evaluations. Cover preflight rejection, disconnection in either segment, completed combinations and recovery by reference search.

`tests/test_routing_relaxation.py` covers setback relaxation. It checks the common-cap rule, bisection order and probe count, and the stop when 0 m fails. It also checks task validation (checkpoint tasks and zero originals rejected, originals recorded once), a quick probe that finds an open route, a probe cut short by its deadline, and a barrier that ends as `disconnected` or `not_found`. Two end-to-end runs go through `launch_routing_run`. The first relaxes a road setback and checks the cap, the tested levels, the resolved setbacks and the summary record. It also checks that every saved geometry carries `original_issues`, including terrain variants in the full Pareto set, and that probe progress rises level by level. The second blocks the corridor with a wall and checks that a failing 0 m level ends with `relaxation_exhausted` without a full search. The frontend parser rejects a relaxation record whose missing cap disagrees with published routes or a stricter level, or whose setbacks and step are not finite. Moving a tower clears the route's `original_issues`.

Connectivity checks cover both endpoint orders. Sample counts only select a side to test first. A sampled cut cannot certify disconnection without exhausting the continuous outer cover, and reversing the check must preserve which original endpoint is isolated.

CUDA routing tests simulate a drop in free device memory after scene upload. They compare normal and reduced workspace results, including tower overlap, crossing length, boundary flags and candidate order. They also check the distinction between the process budget and physical availability, a single cache release and failure before a scene or minimum work tile would exceed the available memory. The corridor score tiling test measures its 2 MiB allowance from the CUDA allocation at test entry so a preceding matrix product cannot consume the fixture's budget. Production checks still include all process allocations.

Checkpoint regressions exercise full footprint checks, tangent disks, boundary pricing and turns, clearance screening before the candidate limit, and whole-route self-intersections. Keep failed searches distinct from certified disconnections.

Terrain classification tests cover uniform inclined planes, raised wide valleys, summit platforms, one-sided benches, missing probes, slope monotonicity and the historical fixed-distance calculation. New submissions and preview requests use the same terrain method. Archived pricing remains reproducible until an explicit upgrade creates a separate case.

The route favorites browser fixture checks that a newly loaded scene defaults to 110 kV, a 30-year icing period and the matching voltage profile, then saves 220 kV, reloads that scene to restore 220 kV and its prices, and confirms another unsaved scene still defaults to 110 kV. It then selects a 50-year period before testing land-use publication. `tests/test_routing_engineering_profiles.py` checks that a saved scene voltage survives reload, that two scenes keep independent voltages, that a terrain-only save keeps the stored voltage, and that a legacy engineering table without the voltage column still returns its icing period and profiles. It also checks that a successful submission keeps the current voltage and period. It checks custom terrain settings on scene save and job submission, reopens an unversioned case, and verifies that only an explicit terrain upgrade submits the whole route collection for a separate evaluation. It reopens reports from two evaluation contexts, checks that an interrupted review releases all waiting actions, and submits a retry. The saved workspace fixture keeps the corridor and filters captured at the click while updating reviewed metrics.

Routing browser regressions also verify failed land-use publication prevents job submission, successful publication completes before submission, and removed scheduling/FM mode controls and explanatory blocks stay absent. Routing task tests distinguish current UI search settings from historical task roundtrips; Jobs regression tests cover cancellation and terminal-state protection.

`tests/test_adjustments.py` covers final geometry differences, concurrent retries, matching evaluator results, case inheritance and assistant queries in both modes. The routing frontend regression also checks tower identity across insertion, movement and deletion.

## Routing corridor qualification

Freeze archived inputs and seed triples. Generate independent feasible witnesses on the same real maps using a separate sampled visibility graph. Store the witness geometry apart from the endpoint manifest. Select cases by baseline failures only, before examining experimental results. Distinguish newly visible routes from newly found routes and verify every displayed variant with the reference evaluator. A local solver failure or a length-bounded cut cannot prove engineering infeasibility.
