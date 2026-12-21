# 停掉本仓库在 8010 和 5176 上的 API 与决策地图，构建前端后重新启动，对应 ./restart.sh --no-pull。
# Windows 原生进程不支持页面内更新：先手动 git pull，再运行本脚本。内存里的任务会清空。
# Windows 会复用进程号，所以不记 pid 文件，而按启动命令行里本仓库的日志路径认出自己启动的进程。
# 本文件须为带 BOM 的 UTF-8：Windows PowerShell 5.1 按系统代码页读不带 BOM 的脚本，中文会乱。
param([string]$Python = $env:PYTHON)

$ErrorActionPreference = "Stop"
# 直接运行 python.exe 不经过 conda 激活，环境里的 PYTHONUTF8 不会生效；日志因此也是 UTF-8。
$env:PYTHONUTF8 = "1"
$ApiPort = 8010
$WebPort = 5176
$Frontend = Join-Path $PSScriptRoot "frontend"
$LogDir = Join-Path $PSScriptRoot "outputs\dev-servers"
$ApiLog = Join-Path $LogDir "api.log"
$WebLog = Join-Path $LogDir "web.log"

function Refuse([string]$Message) {
    Write-Host $Message -ForegroundColor Red
    exit 1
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
    $path
}

function Get-OwnProcesses {
    $all = @(Get-CimInstance Win32_Process)
    $own = @($all | Where-Object {
        $_.Name -eq "cmd.exe" -and $_.CommandLine -and (
            $_.CommandLine.IndexOf($ApiLog, [StringComparison]::OrdinalIgnoreCase) -ge 0 -or
            $_.CommandLine.IndexOf($WebLog, [StringComparison]::OrdinalIgnoreCase) -ge 0)
    } | ForEach-Object { [int]$_.ProcessId })
    do {
        $children = @($all | Where-Object {
            $own -contains [int]$_.ParentProcessId -and $own -notcontains [int]$_.ProcessId
        } | ForEach-Object { [int]$_.ProcessId })
        $own += $children
    } while ($children.Count -gt 0)
    $own
}

function Get-Listeners {
    @(Get-NetTCPConnection -LocalPort $ApiPort, $WebPort -State Listen -ErrorAction SilentlyContinue |
        ForEach-Object { [int]$_.OwningProcess } | Sort-Object -Unique)
}

# 整条命令交给 cmd.exe，由它做重定向；Start-Process 原样传参，避开 PowerShell 5.1 给外部程序加引号的规则。
function Start-Hidden([string]$Command, [string]$Directory, [switch]$Wait) {
    Start-Process cmd.exe -ArgumentList "/c `"$Command`"" -WorkingDirectory $Directory -WindowStyle Hidden -PassThru -Wait:$Wait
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

$Python = Resolve-Python
if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { Refuse "找不到 npm。" }

$own = @(Get-OwnProcesses)
$foreign = @(Get-Listeners | Where-Object { $own -notcontains $_ })
if ($foreign.Count -gt 0) {
    Refuse "端口 $ApiPort 或 $WebPort 被其他程序占用: pid $($foreign -join ', ')。没有重启。"
}
foreach ($id in $own) {
    Write-Host "停止 pid $id"
    Stop-Process -Id $id -Force -ErrorAction SilentlyContinue
}
for ($i = 0; $i -lt 20 -and @(Get-Listeners).Count -gt 0; $i++) { Start-Sleep -Milliseconds 500 }
if (@(Get-Listeners).Count -gt 0) { Refuse "端口 $ApiPort 或 $WebPort 在 10 秒内没有释放，没有启动。" }

New-Item -ItemType Directory -Force $LogDir | Out-Null
$build = Start-Hidden "npm run build > `"$WebLog`" 2>&1" $Frontend -Wait
if ($build.ExitCode -ne 0) {
    Get-Content $WebLog -Tail 40 -Encoding UTF8
    Refuse "前端构建失败。"
}
Start-Hidden "`"$Python`" -m uvicorn backend.app.main:app --host 0.0.0.0 --port $ApiPort > `"$ApiLog`" 2>&1" $PSScriptRoot | Out-Null
Start-Hidden "npm run preview -- --port $WebPort --strictPort >> `"$WebLog`" 2>&1" $Frontend | Out-Null

$ready = (Wait-Http "http://127.0.0.1:$ApiPort/api/v1/health") -and
    (Wait-Http "http://127.0.0.1:$WebPort/") -and
    (Wait-Http "http://127.0.0.1:$WebPort/api/v1/health")
if (-not $ready) {
    foreach ($log in $ApiLog, $WebLog) {
        Write-Host "== $log"
        Get-Content $log -Tail 40 -Encoding UTF8 -ErrorAction SilentlyContinue
    }
    Refuse "服务没有在 90 秒内就绪。日志在 outputs\dev-servers\。"
}
Write-Host "已重启当前代码。内存中的任务已清空。"
Write-Host "页面  http://127.0.0.1:$WebPort"
Write-Host "API   http://127.0.0.1:$ApiPort"
Write-Host "日志  $ApiLog"
Write-Host "      $WebLog"
