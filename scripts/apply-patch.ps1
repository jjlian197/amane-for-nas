<#
.SYNOPSIS
将 Amane for NAS 宿主补丁 (适配上游 Amane v0.33.0) 应用到指定 Amane 源码目录。

.EXAMPLE
.\scripts\apply-patch.ps1 C:\path\to\amane
.\scripts\apply-patch.ps1 -Check C:\path\to\amane
.\scripts\apply-patch.ps1 -Reverse C:\path\to\amane
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$TargetDir = ".",
    [switch]$Check,
    [switch]$Reverse,
    [switch]$Force
)

$ErrorActionPreference = "Stop"

if ($Check -and $Reverse) {
    Write-Error "-Check 与 -Reverse 不能同时使用。"
    exit 2
}

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Error "未找到 git 命令，请先安装 Git for Windows。"
    exit 1
}

if (-not (Test-Path -LiteralPath $TargetDir -PathType Container)) {
    Write-Error "目标目录不存在: $TargetDir"
    exit 1
}
$ResolvedTarget = (Resolve-Path -LiteralPath $TargetDir).Path

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Candidates = @(
    (Join-Path (Split-Path -Parent $ScriptDir) "patches\amane-v0.33.0-organize-plugin.patch"),
    (Join-Path $ScriptDir "patches\amane-v0.33.0-organize-plugin.patch"),
    (Join-Path $ScriptDir "amane-v0.33.0-organize-plugin.patch")
)

$PatchFile = $null
foreach ($candidate in $Candidates) {
    if (Test-Path -LiteralPath $candidate -PathType Leaf) {
        $PatchFile = (Resolve-Path -LiteralPath $candidate).Path
        break
    }
}

if (-not $PatchFile) {
    Write-Error "未找到补丁文件 amane-v0.33.0-organize-plugin.patch"
    exit 1
}

$PyprojectPath = Join-Path $ResolvedTarget "pyproject.toml"
if (-not (Test-Path -LiteralPath $PyprojectPath -PathType Leaf)) {
    Write-Error "目标目录不是有效的 Amane 源码目录 (缺少 pyproject.toml): $ResolvedTarget"
    exit 1
}

$PyprojectText = Get-Content -LiteralPath $PyprojectPath -Raw -Encoding UTF8
if ($PyprojectText -notmatch '(?m)^\s*name\s*=\s*"amane"') {
    Write-Error "目标目录不是有效的 Amane 源码目录 (pyproject.toml 缺少 name = `"amane`"): $ResolvedTarget"
    exit 1
}

$VersionMatch = [regex]::Match($PyprojectText, '(?m)^\s*version\s*=\s*"([^"]+)"')
$AmaneVersion = if ($VersionMatch.Success) { $VersionMatch.Groups[1].Value } else { "unknown" }

if ($AmaneVersion -ne "0.33.0") {
    if (-not $Force) {
        Write-Error "检测到 Amane 版本为 '$AmaneVersion'，本补丁目标版本为 '0.33.0'。请先切换到 tag v0.33.0 (git checkout v0.33.0)，或加 -Force 强行尝试。"
        exit 1
    }
    Write-Warning "检测到 Amane 版本为 '$AmaneVersion'（目标 v0.33.0），已启用 -Force 继续执行。"
}

if ($Check) {
    Write-Host "[检查] 目标目录: $ResolvedTarget (Amane $AmaneVersion)"
    Write-Host "[检查] 补丁文件: $PatchFile"
    & git -C $ResolvedTarget apply --check $PatchFile
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Host "[成功] 补丁可干净应用到 ${ResolvedTarget}。"
}
elseif ($Reverse) {
    Write-Host "[回滚] 正在从 $ResolvedTarget 回滚补丁..."
    & git -C $ResolvedTarget apply --reverse --check $PatchFile
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & git -C $ResolvedTarget apply --reverse $PatchFile
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Host "[成功] 已回滚补丁。"
}
else {
    Write-Host "[应用] 目标目录: $ResolvedTarget (Amane $AmaneVersion)"
    Write-Host "[应用] 补丁文件: $PatchFile"
    & git -C $ResolvedTarget apply --check $PatchFile
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & git -C $ResolvedTarget apply $PatchFile
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Host "[成功] 宿主补丁已应用。下一步请重启/构建 Amane 服务与前端，并在「管理 -> 插件」上传插件 ZIP。"
}
