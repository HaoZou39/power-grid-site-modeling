# 本仓库在 8010 和 5176 上的 API 与决策地图的重启脚本，Windows 原生部署用。
# 不带参数只重启当前代码，对应 ./restart.sh --no-pull；登录时的快捷方式用它。
# -Pull 对应 ./restart.sh：先快进拉取，前端依赖有变化时 npm install，再重启；新进程没有就绪时退回拉取前的提交。
# 拉取失败、工作区不干净、没有上游或 npm install 失败时，不停进程。页面「软件更新」在 Windows 上启动 -Pull。
# 拉完由新副本执行重启，因为 git 可能刚改写了本文件；拉取的进程持有更新锁直到新副本结束。
# Windows 会复用进程号，所以不记 pid 文件，而按启动命令行里本仓库的日志路径认出自己启动的进程。
# 停进程时跳过运行本脚本的进程及其子进程：页面拉起的更新是旧 API 的子进程。
# 内存里的任务不落盘，重启后清空。environment.yml 的变化这里不安装。
# 本文件须为带 BOM 的 UTF-8：Windows PowerShell 5.1 按系统代码页读不带 BOM 的脚本，中文会乱。
param([string]$Python = $env:PYTHON, [switch]$Pull)

$ErrorActionPreference = "Stop"
# 直接运行 python.exe 不经过 conda 激活，环境里的 PYTHONUTF8 不会生效；日志因此也是 UTF-8。
$env:PYTHONUTF8 = "1"
$ApiPort = 8010
$WebPort = 5176
$Self = $PSCommandPath
$Frontend = Join-Path $PSScriptRoot "frontend"
$LogDir = Join-Path $PSScriptRoot "outputs\dev-servers"
$ApiLog = Join-Path $LogDir "api.log"
$WebLog = Join-Path $LogDir "web.log"
$StatusFile = Join-Path $LogDir "update-status.json"
$UpdateId = $env:UPDATE_ID
$UpdateBefore = $env:UPDATE_BEFORE

function Write-Status([string]$Phase, [string]$Message) {
    # 没有更新编号就不是一次更新，保留上次更新的结果给页面。
    if (-not $UpdateId) { return }
    $json = [ordered]@{
        id = $UpdateId; phase = $Phase; before = "$UpdateBefore"; commit = "$(Get-Git 'rev-parse --short HEAD')"; message = $Message
    } | ConvertTo-Json -Compress
    New-Item -ItemType Directory -Force $LogDir | Out-Null
    # 后端按 UTF-8 读 JSON，不能带 BOM。
    [IO.File]::WriteAllText($StatusFile, $json, (New-Object Text.UTF8Encoding $false))
}

function Refuse([string]$Message) {
    Write-Status failed $Message
    Write-Host $Message -ForegroundColor Red
    exit 1
}

# 原生命令经 cmd 执行并合并或丢掉 stderr：PowerShell 5.1 在 Stop 下会把 stderr 当成终止错误。
function Get-Git([string]$Arguments) {
    $out = & cmd.exe /c "git $Arguments 2>nul"
    if ($LASTEXITCODE -ne 0) { return "" }
    "$out".Trim()
}

function Invoke-Shown([string]$Command, [string]$Directory = $PSScriptRoot) {
    Push-Location -LiteralPath $Directory
    try { & cmd.exe /c "$Command 2>&1" | Out-Host } finally { Pop-Location }
    $LASTEXITCODE
}

function Test-FrontendDepsChanged([string]$From, [string]$To) {
    & cmd.exe /c "git diff --quiet $From $To -- frontend/package.json frontend/package-lock.json 2>nul"
    $LASTEXITCODE -ne 0
}

function Lock-Update {
    New-Item -ItemType Directory -Force $LogDir | Out-Null
    try {
        # 独占打开到进程退出，后端打不开这个文件就知道有更新在进行；句柄不被子进程继承。
        $script:UpdateLock = [IO.File]::Open((Join-Path $LogDir "update.lock"), "OpenOrCreate", "ReadWrite", "None")
    } catch [IO.IOException] {
        Write-Host "已有更新在进行。" -ForegroundColor Red
        exit 1
    }
}

function Resolve-Python {
    $path = $Python
    if (-not $path) {
        if (-not (Get-Command conda -ErrorAction SilentlyContinue)) {
            Refuse "找不到 conda。请用 -Python 指定 torch311 的 python.exe。"
        }
        $path = Join-Path (conda info --base | Select-Object -Last 1).Trim() "envs\torch311\python.exe"
    }
    if (-not (Test-Path $path)) { Refuse "找不到 torch311: $path" }
    if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { Refuse "找不到 npm。" }
    $path
}

function Test-Mentions($Process, [string]$Text) {
    $Process.CommandLine -and $Process.CommandLine.IndexOf($Text, [StringComparison]::OrdinalIgnoreCase) -ge 0
}

function Get-OwnProcesses {
    $all = @(Get-CimInstance Win32_Process)
    $own = @{}
    foreach ($p in $all) {
        if ($p.Name -eq "cmd.exe" -and ((Test-Mentions $p $ApiLog) -or (Test-Mentions $p $WebLog))) {
            $own[[int]$p.ProcessId] = $p
        }
    }
    do {
        $added = 0
        foreach ($p in $all) {
            $parent = $own[[int]$p.ParentProcessId]
            # Windows 不改写已退出父进程的编号；比父进程早创建的只是碰上了复用的号。
            if (-not $parent -or $own.ContainsKey([int]$p.ProcessId) -or $p.CreationDate -lt $parent.CreationDate -or (Test-Mentions $p $Self)) {
                continue
            }
            $own[[int]$p.ProcessId] = $p
            $added++
        }
    } while ($added -gt 0)
    @($own.Keys)
}

function Get-Listeners {
    @(Get-NetTCPConnection -LocalPort $ApiPort, $WebPort -State Listen -ErrorAction SilentlyContinue |
        ForEach-Object { [int]$_.OwningProcess } | Sort-Object -Unique)
}

function Find-ForeignListeners {
    $own = @(Get-OwnProcesses)
    @(Get-Listeners | Where-Object { $own -notcontains $_ })
}

function Stop-Own {
    foreach ($id in @(Get-OwnProcesses)) {
        Write-Host "停止 pid $id"
        Stop-Process -Id $id -Force -ErrorAction SilentlyContinue
    }
    for ($i = 0; $i -lt 20 -and @(Get-Listeners).Count -gt 0; $i++) { Start-Sleep -Milliseconds 500 }
    @(Get-Listeners).Count -eq 0
}

# 整条命令交给 cmd.exe，由它做重定向；Start-Process 原样传参，避开 PowerShell 5.1 给外部程序加引号的规则。
function Start-Hidden([string]$Command, [string]$Directory, [switch]$Wait) {
    Start-Process cmd.exe -ArgumentList "/c `"$Command`"" -WorkingDirectory $Directory -WindowStyle Hidden -PassThru -Wait:$Wait
}

# 回滚时追加日志，保留新版本失败的那段。
function Start-Servers([switch]$Append) {
    # 服务不继承更新阶段的变量；继承来的 AGENT_MODEL 会盖过页面保存的助手模型。
    foreach ($name in "UPDATE_ID", "UPDATE_BEFORE", "RESTART_PULLED", "SOFTWARE_UPDATE_FROM_API", "AGENT_MODEL") {
        Remove-Item "Env:$name" -ErrorAction SilentlyContinue
    }
    $write = if ($Append) { ">>" } else { ">" }
    New-Item -ItemType Directory -Force $LogDir | Out-Null
    $build = Start-Hidden "npm run build $write `"$WebLog`" 2>&1" $Frontend -Wait
    if ($build.ExitCode -ne 0) { return $false }
    Start-Hidden "`"$Python`" -m uvicorn backend.app.main:app --host 0.0.0.0 --port $ApiPort $write `"$ApiLog`" 2>&1" $PSScriptRoot | Out-Null
    Start-Hidden "npm run preview -- --port $WebPort --strictPort >> `"$WebLog`" 2>&1" $Frontend | Out-Null
    $true
}

# 不走系统代理：代理可能把 127.0.0.1 也转发出去。
function Wait-Http([string]$Url) {
    $client = New-Object System.Net.WebClient
    $client.Proxy = $null
    for ($i = 0; $i -lt 90; $i++) {
        try { [void]$client.DownloadString($Url); return $true } catch { Start-Sleep -Seconds 1 }
    }
    $false
}

function Test-Healthy {
    (Wait-Http "http://127.0.0.1:$ApiPort/api/v1/health") -and
        (Wait-Http "http://127.0.0.1:$WebPort/") -and
        (Wait-Http "http://127.0.0.1:$WebPort/api/v1/health")
}

function Show-Logs {
    foreach ($log in $ApiLog, $WebLog) {
        Write-Host "== $log 最后 40 行"
        Get-Content $log -Tail 40 -Encoding UTF8 -ErrorAction SilentlyContinue | Out-Host
    }
}

function Write-Summary([string]$Message) {
    Write-Host $Message
    Write-Host "代码  $(Get-Git 'rev-parse --short HEAD')"
    Write-Host "页面  http://127.0.0.1:$WebPort"
    Write-Host "API   http://127.0.0.1:$ApiPort"
    Write-Host "日志  $ApiLog"
    Write-Host "      $WebLog"
}

function Invoke-Pull {
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Refuse "找不到 git，无法拉取。软件仍在运行。" }
    if ((Get-Git "rev-parse --is-inside-work-tree") -ne "true") { Refuse "这里不是 git 仓库，无法拉取。软件仍在运行。" }
    if (Get-Git "status --porcelain") { Refuse "工作区有未提交的修改，已拒绝更新。软件仍在运行。" }
    $upstream = Get-Git "rev-parse --abbrev-ref --symbolic-full-name @{upstream}"
    if (-not $upstream) { Refuse "当前分支没有上游，无法拉取。软件仍在运行。" }
    $script:UpdateBefore = Get-Git "rev-parse HEAD"
    Write-Status pulling "正在拉取 $upstream"
    Write-Host "拉取 $upstream"
    $env:GIT_TERMINAL_PROMPT = "0"
    # 页面拉起的更新没有窗口，凭据管理器的登录框没人能点，会一直占着更新锁。
    $env:GCM_INTERACTIVE = "never"
    if ((Invoke-Shown "git pull --ff-only") -ne 0) {
        Refuse "拉取失败，软件仍在运行。只接受快进；本地提交和冲突都不会被覆盖。"
    }
    $after = Get-Git "rev-parse HEAD"
    Write-Host "代码  $after"
    $pending = Join-Path $LogDir "frontend-install.pending"
    if ((Test-Path -LiteralPath $pending) -or ($UpdateBefore -ne $after -and (Test-FrontendDepsChanged $UpdateBefore $after))) {
        Write-Host "安装前端依赖"
        [IO.File]::WriteAllText($pending, $after)
        if ((Invoke-Shown "npm install" $Frontend) -ne 0) { Refuse "npm install 失败，软件仍在运行。解决安装问题后再次更新会重试安装。" }
        Remove-Item -LiteralPath $pending
    }
}

function Invoke-Rollback {
    Write-Host "新版本没有就绪，正在退回 $UpdateBefore" -ForegroundColor Yellow
    Stop-Own | Out-Null
    $pulled = Get-Git "rev-parse HEAD"
    Invoke-Shown "git reset --hard $UpdateBefore" | Out-Null
    if (Test-FrontendDepsChanged $UpdateBefore $pulled) { Invoke-Shown "npm install" $Frontend | Out-Null }
    if (-not (Start-Servers -Append) -or -not (Test-Healthy)) {
        Show-Logs
        Write-Status failed "新版本没有就绪，退回后仍没有启动成功。日志在 outputs\dev-servers\。"
        exit 1
    }
    Write-Status rolled_back "新版本没有就绪，已退回拉取前的代码并重新启动。内存中的任务已清空。"
    Write-Summary "已退回拉取前的代码并重新启动。内存中的任务已清空。"
    exit 1
}

function Restart-Pulled {
    $script:Python = Resolve-Python
    if (-not $UpdateBefore) { Refuse "缺少拉取前的提交号，没有重启。" }
    # 给 API 留时间把 202 发回页面，再停掉它。
    if ($env:SOFTWARE_UPDATE_FROM_API -eq "1") { Start-Sleep -Seconds 1 }
    Write-Status restarting "正在重启"
    $foreign = @(Find-ForeignListeners)
    if ($foreign.Count -gt 0) { Refuse "端口 $ApiPort 或 $WebPort 被其他程序占用: pid $($foreign -join ', ')。没有重启。" }
    if (-not (Stop-Own)) { Invoke-Rollback }
    if (-not (Start-Servers) -or -not (Test-Healthy)) {
        Show-Logs
        Invoke-Rollback
    }
    Write-Status succeeded "已拉取远端并重新启动。内存中的任务已清空。"
    Write-Summary "已拉取远端并重新启动。内存中的任务已清空。"
}

# 没有拉取前的提交可退，启动失败就报错退出，不动工作区。
function Restart-Current {
    Lock-Update
    $script:Python = Resolve-Python
    $foreign = @(Find-ForeignListeners)
    if ($foreign.Count -gt 0) { Refuse "端口 $ApiPort 或 $WebPort 被其他程序占用: pid $($foreign -join ', ')。没有重启。" }
    if (-not (Stop-Own)) { Refuse "端口 $ApiPort 或 $WebPort 在 10 秒内没有释放，没有启动。" }
    if (-not (Start-Servers) -or -not (Test-Healthy)) {
        Show-Logs
        Refuse "服务没有在 90 秒内就绪。日志在 outputs\dev-servers\。"
    }
    Write-Summary "已重启当前代码。内存中的任务已清空。"
}

function Main {
    Set-Location -LiteralPath $PSScriptRoot
    if (-not $Pull) {
        Restart-Current
    } elseif ($env:RESTART_PULLED -eq "1") {
        Restart-Pulled
    } else {
        Lock-Update
        # 在同一窗口再次执行 -Pull 时，不能把上一次的子进程阶段当成这一次的入口。
        $previous = $env:UPDATE_ID, $env:UPDATE_BEFORE, $env:RESTART_PULLED, $env:PYTHON,
                    $env:GIT_TERMINAL_PROMPT, $env:GCM_INTERACTIVE
        try {
            if (-not $UpdateId) { $script:UpdateId = "$([DateTimeOffset]::UtcNow.ToUnixTimeSeconds())-$PID" }
            Invoke-Pull
            $env:UPDATE_ID = $UpdateId
            $env:UPDATE_BEFORE = $UpdateBefore
            $env:RESTART_PULLED = "1"
            if ($Python) { $env:PYTHON = $Python }
            & (Get-Process -Id $PID).Path -NoProfile -ExecutionPolicy Bypass -File $Self -Pull
            exit $LASTEXITCODE
        } finally {
            $env:UPDATE_ID, $env:UPDATE_BEFORE, $env:RESTART_PULLED, $env:PYTHON,
            $env:GIT_TERMINAL_PROMPT, $env:GCM_INTERACTIVE = $previous
        }
    }
}

# 点号加载时只定义函数，供测试替换系统命令后调用。
# 在已打开的窗口里运行时脚本和窗口同一进程，要在这里放锁，否则锁留到窗口关闭；exit 也会经过 finally。
if ($MyInvocation.InvocationName -ne ".") {
    try { Main } finally { if ($script:UpdateLock) { $script:UpdateLock.Dispose() } }
}
