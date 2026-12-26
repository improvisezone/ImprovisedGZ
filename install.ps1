param(
    [string]$GameDir = ''
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$dllSrc = Join-Path $Root 'loader\xinput9_1_0.dll'
$modsSrc = Join-Path $Root 'ModDev\mods'
$launchOption = '--vfs-fs dropzone --vfs-archive archives_win64/initial --vfs-archive archives_win64/supplemental --vfs-archive archives_win64/optional --vfs-fs .'

function Fail([string]$Message) {
    Write-Host ''
    Write-Host ('ERROR: ' + $Message)
    exit 1
}

function Find-SteamGameDir {
    try {
        $steam = (Get-ItemProperty -Path 'HKCU:\Software\Valve\Steam' -Name SteamPath -ErrorAction SilentlyContinue).SteamPath
        if (-not $steam) { return '' }
        $cand = Join-Path $steam 'steamapps\common\GenerationZero'
        if (Test-Path (Join-Path $cand 'GenerationZero_F.exe')) { return $cand }
        $vdf = Join-Path $steam 'steamapps\libraryfolders.vdf'
        if (Test-Path $vdf) {
            $text = Get-Content -Raw -LiteralPath $vdf
            foreach ($m in [regex]::Matches($text, '"path"\s+"([^"]+)"')) {
                $lib = $m.Groups[1].Value -replace '\\\\', '\'
                $cand = Join-Path $lib 'steamapps\common\GenerationZero'
                if (Test-Path (Join-Path $cand 'GenerationZero_F.exe')) { return $cand }
            }
        }
    } catch { }
    return ''
}

if (-not (Test-Path -LiteralPath $dllSrc)) { Fail ('Loader DLL not found: ' + $dllSrc) }
if (-not (Test-Path -LiteralPath $modsSrc)) { Fail ('Example mods folder not found: ' + $modsSrc) }

if (Get-Process -Name 'GenerationZero_F' -ErrorAction SilentlyContinue) {
    Fail 'Generation Zero is running. Close the game before installing.'
}

if (-not $GameDir) {
    $auto = Find-SteamGameDir
    Add-Type -AssemblyName System.Windows.Forms
    $dlg = New-Object System.Windows.Forms.FolderBrowserDialog
    $dlg.Description = 'Select the Generation Zero game folder (the folder with GenerationZero_F.exe and archives_win64).'
    $dlg.ShowNewFolderButton = $false
    if ($auto -and (Test-Path -LiteralPath $auto)) { $dlg.SelectedPath = $auto }
    if ($dlg.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) {
        Write-Host 'Cancelled.'
        exit 1
    }
    $GameDir = $dlg.SelectedPath
}

if (-not (Test-Path -LiteralPath $GameDir)) { Fail ('Game folder not found: ' + $GameDir) }
$GameDir = (Resolve-Path -LiteralPath $GameDir).Path
$gameExe = Join-Path $GameDir 'GenerationZero_F.exe'
if (-not (Test-Path -LiteralPath $gameExe)) {
    Fail ('GenerationZero_F.exe was not found in: ' + $GameDir)
}

$moddev = Join-Path $GameDir 'ModDev'
$targetMods = Join-Path $moddev 'mods'
$backups = Join-Path $moddev 'backups'
$targetDll = Join-Path $GameDir 'xinput9_1_0.dll'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'

foreach ($dir in @($moddev, $targetMods, (Join-Path $moddev 'logs'), (Join-Path $moddev 'state'), $backups, (Join-Path $GameDir 'dropzone'))) {
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
}

Write-Host ('Game folder: ' + $GameDir)
Write-Host ''

# 1. Loader DLL (back up an existing file if it is different).
$copyDll = $true
if (Test-Path -LiteralPath $targetDll) {
    $oldHash = (Get-FileHash -LiteralPath $targetDll -Algorithm SHA256).Hash
    $newHash = (Get-FileHash -LiteralPath $dllSrc -Algorithm SHA256).Hash
    if ($oldHash -eq $newHash) {
        $copyDll = $false
        Write-Host 'Loader DLL is already up to date.'
    } else {
        $bdir = Join-Path $backups ($stamp + '-install-overlay')
        New-Item -ItemType Directory -Force -Path $bdir | Out-Null
        Copy-Item -LiteralPath $targetDll -Destination (Join-Path $bdir 'xinput9_1_0.dll') -Force
        Write-Host ('Backed up existing xinput9_1_0.dll to: ' + $bdir)
    }
}
if ($copyDll) {
    Copy-Item -LiteralPath $dllSrc -Destination $targetDll -Force
    Write-Host ('Installed loader DLL: ' + $targetDll)
}

# 2. Built-in mods (mod.json only; back up any existing mod folder with the same name).
$modCount = 0
foreach ($src in (Get-ChildItem -LiteralPath $modsSrc -Directory | Sort-Object Name)) {
    $dst = Join-Path $targetMods $src.Name
    if (Test-Path -LiteralPath $dst) {
        $bdir = Join-Path $backups ($stamp + '-install-mods')
        New-Item -ItemType Directory -Force -Path $bdir | Out-Null
        $bdst = Join-Path $bdir $src.Name
        Copy-Item -LiteralPath $dst -Destination $bdst -Recurse -Force
        Remove-Item -LiteralPath $dst -Recurse -Force
        Write-Host ('Backed up existing mod: ' + $src.Name)
    }
    Copy-Item -LiteralPath $src.FullName -Destination $dst -Recurse -Force
    $modCount += 1
}
Write-Host ('Installed ' + $modCount + ' mods to: ' + $targetMods)

# 3. Link ImprovisedGZ Studio to the game folder in its per-user config.
$cfgDir = Join-Path $env:APPDATA 'ImprovisedGZStudio'
New-Item -ItemType Directory -Force -Path $cfgDir | Out-Null
$cfgPath = Join-Path $cfgDir 'config.json'
$oldCfg = Join-Path $env:APPDATA 'GZAssetStudio\config.json'
if (-not (Test-Path -LiteralPath $cfgPath) -and (Test-Path -LiteralPath $oldCfg)) {
    Copy-Item -LiteralPath $oldCfg -Destination $cfgPath -Force
}
$cfg = $null
if (Test-Path -LiteralPath $cfgPath) {
    try {
        $raw = Get-Content -Raw -LiteralPath $cfgPath
        if ($raw -and $raw.Trim()) { $cfg = $raw | ConvertFrom-Json }
    } catch { $cfg = $null }
}
if ($null -eq $cfg) { $cfg = New-Object PSObject }
if ($cfg.PSObject.Properties['root'] -and -not (Test-Path -LiteralPath ([string]$cfg.root))) {
    $cfg.PSObject.Properties.Remove('root')
}
$cfg | Add-Member -NotePropertyName game_dir -NotePropertyValue $GameDir -Force
$unpacked = Join-Path $moddev 'extracted\game-unpacked'
if (Test-Path -LiteralPath $unpacked) {
    $cfg | Add-Member -NotePropertyName root -NotePropertyValue $unpacked -Force
}
$json = $cfg | ConvertTo-Json -Depth 5
[System.IO.File]::WriteAllText($cfgPath, $json, (New-Object System.Text.UTF8Encoding($false)))
Write-Host ('Linked ImprovisedGZ Studio to the game folder (config: ' + $cfgPath + ')')

Write-Host ''
Write-Host 'Done. Next steps:'
Write-Host '1. Set this Steam launch option for Generation Zero (Properties > Launch options):'
Write-Host ('   ' + $launchOption)
Write-Host '2. Start Generation Zero. Press F8 in game to open the mod menu and tick mods.'
Write-Host '   F6 toggles God Mode. F9 spawns an AI Adventurer test human.'
Write-Host '3. Start ImprovisedGZStudio\ImprovisedGZStudio.exe from this package. Use Game Folder... to change the linked game folder.'
exit 0
