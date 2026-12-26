param(
    [string]$Python = '',
    [string]$ApexPredatorDir = '',
    [switch]$SkipInstall
)

# Build ImprovisedGZ Studio (ImprovisedGZStudio.exe) from source in this repo.
#
# Requirements:
#   - Windows 10/11 x64
#   - Python 3.12 (python.exe on PATH, or pass -Python <path>)
#   - ApexPredator (ApexPredator.exe, hashes.db, modules\) in tools\apexpredator
#     next to this repo (ModDev layout) or pass -ApexPredatorDir <path>.
#
# Output: ImprovisedGZStudio\ImprovisedGZStudio.exe (git-ignored; attach it to a
# GitHub Release, not a commit).

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $MyInvocation.MyCommand.Path
$studio = Join-Path $repo 'apps\gz-asset-studio'
$spec = Join-Path $studio 'ImprovisedGZStudio.spec'
$venv = Join-Path $repo '.venv-studio'
$venvPy = Join-Path $venv 'Scripts\python.exe'
$outDir = Join-Path $repo 'ImprovisedGZStudio'
$outExe = Join-Path $outDir 'ImprovisedGZStudio.exe'

if (-not (Test-Path -LiteralPath $spec)) { throw ('Spec not found: ' + $spec) }

# Locate ApexPredator.
if ($ApexPredatorDir) {
    $apex = (Resolve-Path -LiteralPath $ApexPredatorDir).Path
} elseif ($env:APEXPREDATOR_DIR) {
    $apex = (Resolve-Path -LiteralPath $env:APEXPREDATOR_DIR).Path
} else {
    $candidates = @(
        (Join-Path $repo 'tools\apexpredator'),
        (Join-Path (Split-Path -Parent $repo) 'tools\apexpredator')
    )
    $apex = $candidates | Where-Object { Test-Path -LiteralPath (Join-Path $_ 'ApexPredator.exe') } | Select-Object -First 1
    if (-not $apex) {
        throw ('ApexPredator not found. Put ApexPredator.exe, hashes.db and modules\ in tools\apexpredator, or pass -ApexPredatorDir <path>.')
    }
    $apex = (Resolve-Path -LiteralPath $apex).Path
}
if (-not (Test-Path -LiteralPath (Join-Path $apex 'ApexPredator.exe'))) {
    throw ('ApexPredator.exe not found in: ' + $apex)
}

# Locate Python.
$pyArgs = @()
if (-not $Python) {
    $cmd = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($cmd) {
        $Python = $cmd.Source
    } else {
        $cmd = Get-Command py.exe -ErrorAction SilentlyContinue
        if ($cmd) { $Python = $cmd.Source; $pyArgs = @('-3.12') }
        else { throw 'Python 3.12 not found. Install it or pass -Python <path to python.exe>.' }
    }
}

if (-not (Test-Path -LiteralPath $venvPy)) {
    Write-Host ('Creating build venv: ' + $venv)
    & $Python @pyArgs -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw ('venv creation failed: ' + $LASTEXITCODE) }
}
if (-not $SkipInstall) {
    Write-Host 'Installing build dependencies...'
    & $venvPy -m pip install --disable-pip-version-check -r (Join-Path $studio 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw ('pip install failed: ' + $LASTEXITCODE) }
}

$oldApex = $env:APEXPREDATOR_DIR
$env:APEXPREDATOR_DIR = $apex
try {
    Write-Host ('Building ImprovisedGZ Studio with ApexPredator at: ' + $apex)
    Push-Location -LiteralPath $studio
    try {
        & $venvPy -m PyInstaller --noconfirm --clean ImprovisedGZStudio.spec
        if ($LASTEXITCODE -ne 0) { throw ('PyInstaller failed: ' + $LASTEXITCODE) }
    } finally {
        Pop-Location
    }
} finally {
    if ($null -eq $oldApex) { Remove-Item Env:APEXPREDATOR_DIR -ErrorAction SilentlyContinue }
    else { $env:APEXPREDATOR_DIR = $oldApex }
}

$built = Join-Path $studio 'dist\ImprovisedGZStudio.exe'
if (-not (Test-Path -LiteralPath $built)) { throw ('Build output not found: ' + $built) }
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
Copy-Item -LiteralPath $built -Destination $outExe -Force
$size = (Get-Item -LiteralPath $outExe).Length
$hash = (Get-FileHash -LiteralPath $outExe -Algorithm SHA256).Hash
Write-Host ''
Write-Host ('Built:  ' + $outExe)
Write-Host ('Size:   ' + [math]::Round($size / 1MB, 1) + ' MB')
Write-Host ('SHA256: ' + $hash)
exit 0
