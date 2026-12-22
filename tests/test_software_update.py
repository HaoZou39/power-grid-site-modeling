"""Password gate and restart guard. These tests do not pull or restart the live servers."""

from __future__ import annotations

import codecs
import os
import shutil
import signal
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from backend.app import software_update
from backend.app.software_update import UpdateRejected, begin_update, read_status, reset_for_tests

ROOT = Path(__file__).resolve().parents[1]
POWERSHELL = shutil.which("powershell") or shutil.which("pwsh")


@pytest.fixture(autouse=True)
def _clear_lockout(monkeypatch: pytest.MonkeyPatch) -> None:
    reset_for_tests()
    monkeypatch.setenv("UPDATE_PASSWORD", "s3cret")


def _git(repo: Path, *args: str) -> None:
    env = os.environ.copy()
    env.update({
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
        "GIT_TERMINAL_PROMPT": "0",
    })
    subprocess.run(["git", "-C", str(repo), *args], check=True, env=env, capture_output=True, text=True)


def _repo(tmp_path: Path, *, upstream: bool) -> Path:
    repo = tmp_path / "checkout"
    repo.mkdir()
    _git(repo, "init")
    (repo / "README").write_text("a\n", encoding="utf-8")
    _git(repo, "add", "README")
    _git(repo, "commit", "-m", "init")
    if upstream:
        bare = tmp_path / "origin.git"
        subprocess.run(["git", "init", "--bare", str(bare)], check=True, capture_output=True)
        _git(repo, "remote", "add", "origin", str(bare))
        _git(repo, "push", "-u", "origin", "HEAD")
    return repo


def test_correct_password_spawns_without_putting_it_on_the_command(tmp_path: Path) -> None:
    repo = _repo(tmp_path, upstream=True)
    seen: list[tuple[Path, str]] = []

    def spawn(root: Path, update_id: str) -> None:
        seen.append((root, update_id))

    accepted = begin_update("s3cret", root=repo, spawn=spawn)
    assert seen == [(repo, accepted["id"])]
    assert "s3cret" not in accepted["id"]
    assert "s3cret" not in accepted["message"]
    assert "断开" in accepted["message"]


def test_missing_password_config_does_not_spawn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("UPDATE_PASSWORD")
    repo = _repo(tmp_path, upstream=True)

    def spawn(_root: Path, _update_id: str) -> None:
        raise AssertionError("spawned")

    with pytest.raises(UpdateRejected) as caught:
        begin_update("s3cret", root=repo, spawn=spawn)
    assert caught.value.status == 503


def test_windows_page_update_spawns_like_linux(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = _repo(tmp_path, upstream=True)
    monkeypatch.setattr(software_update.os, "name", "nt")
    seen: list[str] = []
    accepted = begin_update("s3cret", root=repo, spawn=lambda _root, update_id: seen.append(update_id))
    assert seen == [accepted["id"]]


def test_wrong_password_does_not_spawn(tmp_path: Path) -> None:
    repo = _repo(tmp_path, upstream=True)

    def spawn(_root: Path, _update_id: str) -> None:
        raise AssertionError("spawned")

    with pytest.raises(UpdateRejected) as caught:
        begin_update("nope", root=repo, spawn=spawn)
    assert caught.value.status == 401


def test_five_failures_lock_the_next_attempt(tmp_path: Path) -> None:
    repo = _repo(tmp_path, upstream=True)

    def spawn(_root: Path, _update_id: str) -> None:
        raise AssertionError("spawned")

    for _ in range(5):
        with pytest.raises(UpdateRejected) as caught:
            begin_update("nope", root=repo, spawn=spawn, now=1_000.0)
        assert caught.value.status == 401
    with pytest.raises(UpdateRejected) as locked:
        begin_update("s3cret", root=repo, spawn=spawn, now=1_010.0)
    assert locked.value.status == 429
    begin_update("s3cret", root=repo, spawn=lambda _root, _update_id: None, now=1_061.0)


def test_dirty_worktree_is_rejected(tmp_path: Path) -> None:
    repo = _repo(tmp_path, upstream=True)
    (repo / "local.txt").write_text("dirty\n", encoding="utf-8")
    with pytest.raises(UpdateRejected) as caught:
        begin_update("s3cret", root=repo, spawn=lambda _root, _update_id: None)
    assert caught.value.status == 409
    assert caught.value.code == "update_dirty"


def test_missing_upstream_is_rejected(tmp_path: Path) -> None:
    repo = _repo(tmp_path, upstream=False)
    with pytest.raises(UpdateRejected) as caught:
        begin_update("s3cret", root=repo, spawn=lambda _root, _update_id: None)
    assert caught.value.code == "update_no_upstream"


def test_a_held_lock_rejects_a_second_update(tmp_path: Path) -> None:
    repo = _repo(tmp_path, upstream=True)
    lock = repo / "outputs" / "dev-servers" / "update.lock"
    lock.parent.mkdir(parents=True)
    ready = tmp_path / "ready"
    holder = subprocess.Popen(
        ["bash", "-c", 'exec 9>"$1"; flock 9; echo ready > "$2"; sleep 30', "bash", str(lock), str(ready)],
        start_new_session=True,
    )
    try:
        deadline = time.time() + 5
        while time.time() < deadline and not ready.exists():
            time.sleep(0.05)
        assert ready.exists()
        with pytest.raises(UpdateRejected) as caught:
            begin_update("s3cret", root=repo, spawn=lambda _root, _update_id: None)
        assert caught.value.status == 409
        assert caught.value.code == "update_busy"
    finally:
        holder.send_signal(signal.SIGTERM)
        holder.wait(timeout=5)


def test_status_hides_the_password_and_reports_a_finished_run(tmp_path: Path) -> None:
    repo = _repo(tmp_path, upstream=False)
    status_path = repo / "outputs" / "dev-servers" / "update-status.json"
    status_path.parent.mkdir(parents=True)
    status_path.write_text(
        '{"id":"run-1","phase":"rolled_back","before":"abc","commit":"abc","message":"已退回"}',
        encoding="utf-8",
    )
    status = read_status(repo)
    assert status["configured"] is True
    assert status["updating"] is False
    assert status["result"] == "rolled_back"
    assert status["id"] == "run-1"
    assert "s3cret" not in str(status)


def test_status_message_with_quotes_stays_readable(tmp_path: Path) -> None:
    repo = _repo(tmp_path, upstream=False)
    message = 'pid 1 "python" a\\b'
    log_dir = repo / "outputs" / "dev-servers"
    subprocess.run(
        ["bash", "-c", 'source "$1"; ROOT="$2"; LOG_DIR="$3"; STATUS_FILE="$3/update-status.json"; UPDATE_ID=run-2 write_status failed "$4"',
         "bash", str(ROOT / "restart.sh"), str(repo), str(log_dir), message],
        check=True,
    )
    status = read_status(repo)
    assert (status["id"], status["result"], status["message"]) == ("run-2", "failed", message)


@pytest.mark.parametrize("build_exit", [0, 1])
def test_shared_map_build_and_start(tmp_path: Path, build_exit: int) -> None:
    (tmp_path / "frontend").mkdir()
    logs = tmp_path / "logs"
    logs.mkdir()
    script = """
        source "$1"
        ROOT="$2"
        LOG_DIR="$ROOT/logs"
        PYTHON=/test/python
        build_exit="$3"
        npm() { echo "npm $*" >> "$ROOT/commands"; return "$build_exit"; }
        detach() { shift; echo "$*" >> "$ROOT/commands"; }
        start_servers
    """
    result = subprocess.run(
        ["bash", "-c", script, "bash", str(ROOT / "restart.sh"), str(tmp_path), str(build_exit)],
        capture_output=True, text=True,
    )
    assert result.returncode == build_exit, result.stderr
    expected = ["npm run build"]
    if not build_exit:
        expected += [
            "/test/python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8010",
            "npm run preview -- --port 5176 --strictPort",
        ]
    assert (tmp_path / "commands").read_text().splitlines() == expected


@pytest.mark.parametrize("healthy_exit", [0, 1])
def test_no_pull_restarts_the_current_commit_without_update_status(tmp_path: Path, healthy_exit: int) -> None:
    repo = _repo(tmp_path, upstream=False)
    (repo / "README").write_text("uncommitted\n", encoding="utf-8")
    script = """
        source "$1"
        ROOT="$2"
        LOG_DIR="$ROOT/outputs/dev-servers"
        STATUS_FILE="$LOG_DIR/update-status.json"
        healthy_exit="$3"
        resolve_python() { :; }
        ensure_npm() { :; }
        stop_listeners() { echo stop >> "$ROOT/commands"; }
        start_servers() { echo start >> "$ROOT/commands"; }
        healthy() { return "$healthy_exit"; }
        show_log() { :; }
        main --no-pull
    """
    result = subprocess.run(
        ["bash", "-c", script, "bash", str(ROOT / "restart.sh"), str(repo), str(healthy_exit)],
        capture_output=True, text=True,
    )
    assert result.returncode == healthy_exit, result.stderr
    assert (repo / "commands").read_text().splitlines() == ["stop", "start"]
    assert not (repo / "outputs" / "dev-servers" / "update-status.json").exists()
    assert (repo / "README").read_text(encoding="utf-8") == "uncommitted\n"


def test_pull_retries_failed_install_before_restart(tmp_path: Path) -> None:
    repo = _repo(tmp_path, upstream=True)
    clone = tmp_path / "clone"
    _git(repo, "clone", str(tmp_path / "origin.git"), str(clone))
    (repo / "frontend").mkdir()
    (repo / "frontend/package.json").write_text("{}")
    _git(repo, "add", "frontend/package.json")
    _git(repo, "commit", "-m", "change dependencies")
    _git(repo, "push", "origin", "HEAD")
    logs = tmp_path / "logs"
    logs.mkdir()
    script = """
        set -eu
        source "$1"
        ROOT="$2"
        LOG_DIR="$3"
        UPDATE_ID=""
        npm() { echo "$1" >> "$LOG_DIR/calls"; return "$exit_code"; }
        exit_code="$4"
        prepare_pull
        echo ready >> "$LOG_DIR/calls"
    """
    for install_exit in (1, 1, 0, 0):
        result = subprocess.run(["bash", "-c", script, "bash", str(ROOT / "restart.sh"),
                                 str(clone), str(logs), str(install_exit)], capture_output=True, text=True)
        assert result.returncode == install_exit, result.stderr
    assert (logs / "calls").read_text().splitlines() == ["install"] * 3 + ["ready"] * 2


def test_windows_restart_script_is_utf8_with_bom() -> None:
    raw = (ROOT / "restart.ps1").read_bytes()
    assert raw.startswith(codecs.BOM_UTF8) and not raw[3:].startswith(codecs.BOM_UTF8)


@pytest.mark.skipif(not POWERSHELL, reason="PowerShell is not installed")
def test_windows_restart_script_parses() -> None:
    command = (
        "$e = $null; [void][System.Management.Automation.Language.Parser]::ParseFile("
        f"'{ROOT / 'restart.ps1'}', [ref]$null, [ref]$e); $e.Count"
    )
    errors = subprocess.run(
        [POWERSHELL, "-NoProfile", "-Command", command],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    assert errors == "0"


def _run_with_restart_ps1(tmp_path: Path, body: str, **popen) -> subprocess.CompletedProcess[str] | subprocess.Popen[str]:
    """Dot-source restart.ps1 so its functions run without Main; body may replace system commands."""
    script = tmp_path / "check.ps1"
    # Windows PowerShell 5.1 needs the BOM to read the Chinese text as UTF-8.
    script.write_text(f". '{ROOT / 'restart.ps1'}'\n" + textwrap.dedent(body), encoding="utf-8-sig")
    command = [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)]
    if popen:
        return subprocess.Popen(command, text=True, **popen)
    return subprocess.run(command, check=True, capture_output=True, text=True)


@pytest.mark.skipif(not POWERSHELL, reason="PowerShell is not installed")
def test_windows_pull_retries_failed_install_before_restart(tmp_path: Path) -> None:
    result = _run_with_restart_ps1(tmp_path, r"""
        $LogDir = $PSScriptRoot
        $head = 'old'
        $calls = 0
        function Get-Git($arg) {
            switch ($arg) {
                'rev-parse --is-inside-work-tree' { 'true' }
                'rev-parse HEAD' { $head }
                'rev-parse --abbrev-ref --symbolic-full-name @{upstream}' { 'origin/master' }
            }
        }
        function Write-Status {}
        function Refuse { throw 'refused' }
        function Test-FrontendDepsChanged { $true }
        function Invoke-Shown($command) {
            if ($command -eq 'git pull --ff-only') { $script:head = 'new'; return 0 }
            if ($command -ne 'npm install') { throw $command }
            $script:calls++
            return $installExit
        }
        foreach ($installExit in 1,1,0,0) {
            try { Invoke-Pull; 'ready' } catch {
                if ($_.Exception.Message -ne 'refused') { throw }
                'blocked'
            }
        }
        "calls=$calls"
    """)
    steps = [s for s in result.stdout.splitlines() if s in ('ready', 'blocked') or s.startswith('calls=')]
    assert steps == ["blocked", "blocked", "ready", "ready", "calls=3"]


@pytest.mark.skipif(not POWERSHELL, reason="PowerShell is not installed")
def test_windows_pull_does_not_leave_restart_phase_in_open_window(tmp_path: Path):
    (tmp_path / "child.ps1").write_text(
        'if ($env:RESTART_PULLED -ne "1" -or $env:UPDATE_BEFORE -ne "base") { exit 2 }\nexit 0\n'
    )
    (tmp_path / "parent.ps1").write_text(textwrap.dedent(f"""
        . '{ROOT / 'restart.ps1'}'
        $Pull = $true
        $Self = Join-Path $PSScriptRoot child.ps1
        function Lock-Update {{}}
        function Invoke-Pull {{ $script:UpdateBefore = 'base' }}
        Main
    """), encoding="utf-8-sig")
    result = _run_with_restart_ps1(tmp_path, r"""
        $env:UPDATE_ID = $env:UPDATE_BEFORE = $env:RESTART_PULLED = $null
        & (Join-Path $PSScriptRoot parent.ps1)
        "$LASTEXITCODE|$env:UPDATE_ID|$env:UPDATE_BEFORE|$env:RESTART_PULLED"
    """)
    assert result.stdout.strip() == "0|||"


@pytest.mark.skipif(not POWERSHELL, reason="PowerShell is not installed")
def test_windows_restart_stops_its_servers_but_not_itself_or_reused_pids(tmp_path: Path) -> None:
    result = _run_with_restart_ps1(tmp_path, r"""
        $ApiLog = 'E:\psm\outputs\dev-servers\api.log'
        $WebLog = 'E:\psm\outputs\dev-servers\web.log'
        $Self = 'E:\psm\restart.ps1'
        $start = Get-Date '2026-12-21T08:00:00'
        function P($id, $parent, $minutes, $name, $command) {
            [pscustomobject]@{ ProcessId = $id; ParentProcessId = $parent; CreationDate = $start.AddMinutes($minutes); Name = $name; CommandLine = $command }
        }
        function Get-CimInstance {
            P 10 1 0 'cmd.exe' 'cmd.exe /c ""C:\conda\python.exe" -m uvicorn backend.app.main:app > "E:\PSM\outputs\dev-servers\api.log" 2>&1"'
            P 11 10 1 'python.exe' 'python.exe -m uvicorn backend.app.main:app'
            P 12 11 60 'powershell.exe' 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File E:\psm\restart.ps1 -Pull'
            P 13 12 61 'powershell.exe' 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File E:\psm\restart.ps1 -Pull'
            P 14 13 62 'cmd.exe' 'cmd.exe /c "npm install 2>&1"'
            P 20 999 0 'cmd.exe' 'cmd.exe /c "npm run preview -- --port 5176 --strictPort >> "E:\psm\outputs\dev-servers\web.log" 2>&1"'
            P 21 20 1 'node.exe' 'node.exe vite preview'
            P 30 11 -30 'notepad.exe' 'notepad.exe'
            P 40 5 0 'cmd.exe' 'cmd.exe /c dir'
        }
        (@(Get-OwnProcesses) | Sort-Object) -join ','
    """)
    assert result.stdout.strip() == "10,11,20,21"


@pytest.mark.skipif(not POWERSHELL, reason="PowerShell is not installed")
def test_windows_update_status_is_read_by_the_api(tmp_path: Path) -> None:
    message = 'pid 1 "python" a\\b 已退回'
    log_dir = tmp_path / "outputs" / "dev-servers"
    _run_with_restart_ps1(tmp_path, f"""
        $LogDir = '{log_dir}'
        $StatusFile = Join-Path $LogDir 'update-status.json'
        $UpdateId = 'run-3'
        $UpdateBefore = 'abc'
        function Get-Git {{ 'def' }}
        Write-Status rolled_back '{message}'
    """)
    assert not (log_dir / "update-status.json").read_bytes().startswith(codecs.BOM_UTF8)
    status = read_status(tmp_path)
    assert (status["id"], status["result"], status["message"]) == ("run-3", "rolled_back", message)


@pytest.mark.skipif(not POWERSHELL, reason="PowerShell is not installed")
def test_windows_restart_releases_the_lock_when_run_inside_an_open_window(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    shutil.copy(ROOT / "restart.ps1", tmp_path)
    monkeypatch.delenv("UPDATE_ID", raising=False)
    lock = tmp_path / "outputs" / "dev-servers" / "update.lock"
    result = _run_with_restart_ps1(tmp_path, f"""
        & '{tmp_path / 'restart.ps1'}' -Python '{tmp_path / 'missing.exe'}'
        $code = $LASTEXITCODE
        $stream = [IO.File]::Open('{lock}', 'Open', 'ReadWrite', 'None')
        $stream.Dispose()
        "exit $code"
    """)
    assert result.stdout.splitlines()[-1] == "exit 1"


@pytest.mark.skipif(os.name != "nt", reason="Windows file-sharing lock")
def test_windows_update_lock_is_seen_while_restart_holds_it(tmp_path: Path) -> None:
    log_dir = tmp_path / "outputs" / "dev-servers"
    holder = _run_with_restart_ps1(tmp_path, f"""
        $LogDir = '{log_dir}'
        Lock-Update
        'ready'
        Start-Sleep -Seconds 30
    """, stdout=subprocess.PIPE)
    try:
        assert holder.stdout.readline().strip() == "ready"
        assert software_update.update_in_progress(tmp_path)
    finally:
        holder.kill()
        holder.wait(timeout=5)
    assert not software_update.update_in_progress(tmp_path)


def test_started_servers_do_not_keep_the_update_lock(tmp_path: Path) -> None:
    repo = _repo(tmp_path, upstream=False)
    log_dir = repo / "outputs" / "dev-servers"
    started = subprocess.run(
        ["bash", "-c", 'source "$1"; LOG_DIR="$2"; hold_lock; detach "$2/server.log" sleep 30; echo $!',
         "bash", str(ROOT / "restart.sh"), str(log_dir)],
        check=True, capture_output=True, text=True,
    )
    server = int(started.stdout.strip())
    try:
        assert read_status(repo)["updating"] is False
    finally:
        os.kill(server, signal.SIGTERM)


def test_started_servers_do_not_inherit_the_update_phase(tmp_path: Path) -> None:
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    subprocess.run(
        ["bash", "-c",
         'source "$1"; export RESTART_PULLED=1 UPDATE_BEFORE=abc UPDATE_ID=run-1 SOFTWARE_UPDATE_FROM_API=1; '
         'detach "$2/server.log" env; wait',
         "bash", str(ROOT / "restart.sh"), str(log_dir)],
        check=True,
    )
    names = {line.split("=", 1)[0] for line in (log_dir / "server.log").read_text().splitlines()}
    assert not names & {"RESTART_PULLED", "UPDATE_BEFORE", "UPDATE_ID", "SOFTWARE_UPDATE_FROM_API"}


def test_restart_kill_tree_skips_its_own_process(tmp_path: Path) -> None:
    marker = tmp_path / "alive"
    parent = textwrap.dedent(
        """
        import os, subprocess, sys, time
        marker, script = sys.argv[1], sys.argv[2]
        subprocess.Popen(
            ["bash", "-c", 'source "$1"; kill_tree "$2"; echo alive > "$3"', "bash", script, str(os.getpid()), marker],
            start_new_session=True,
        )
        time.sleep(5)
        sys.exit(0)
        """
    )
    proc = subprocess.run(
        [sys.executable, "-c", parent, str(marker), str(ROOT / "restart.sh")],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == -signal.SIGTERM, proc.stderr
    for _ in range(50):
        if marker.exists():
            break
        time.sleep(0.05)
    assert marker.read_text(encoding="utf-8").strip() == "alive"
