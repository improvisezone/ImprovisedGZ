$ErrorActionPreference = 'Stop'

$cfgPath = Join-Path $env:APPDATA 'ImprovisedGZStudio\config.json'
$oldCfgPath = Join-Path $env:APPDATA 'GZAssetStudio\config.json'
if (-not (Test-Path -LiteralPath $cfgPath) -and (Test-Path -LiteralPath $oldCfgPath)) {
    $cfgPath = $oldCfgPath
}
if (-not (Test-Path -LiteralPath $cfgPath)) {
    Write-Host 'No linked game folder found. Run Install GZ Mods first.'
    exit 1
}
try {
    $cfg = Get-Content -Raw -LiteralPath $cfgPath | ConvertFrom-Json
    $gameDir = [string]$cfg.game_dir
} catch {
    Write-Host ('Cannot read config: ' + $cfgPath)
    exit 1
}
if (-not $gameDir) {
    Write-Host 'No game folder is linked. Run Install GZ Mods again, or use Game Folder... in ImprovisedGZ Studio.'
    exit 1
}
$exe = Join-Path $gameDir 'GenerationZero_F.exe'
if (-not (Test-Path -LiteralPath $exe)) {
    Write-Host ('GenerationZero_F.exe was not found in: ' + $gameDir)
    exit 1
}
if (-not (Get-Process -Name 'steam' -ErrorAction SilentlyContinue)) {
    Write-Host 'Steam is not running. Start Steam first, or set the Steam launch option and start the game from Steam.'
    exit 1
}
$args = '--vfs-fs dropzone --vfs-archive archives_win64/initial --vfs-archive archives_win64/supplemental --vfs-archive archives_win64/optional --vfs-fs .'
Start-Process -FilePath $exe -ArgumentList $args -WorkingDirectory $gameDir
Write-Host ('Started Generation Zero with mods from: ' + $gameDir)
exit 0
