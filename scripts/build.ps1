# Build the one-folder exe (dist\FLKitsManager\FLKitsManager.exe) and smoke-test it.
# Used by the local post-commit hook (scripts\hooks\post-commit) and by the release workflow.
#   .\scripts\build.ps1                  # with .venv\Scripts\python
#   .\scripts\build.ps1 -Python python   # with the python on PATH (CI)
param([string]$Python = ".venv\Scripts\python.exe")

$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
$commit = try { git rev-parse --short HEAD } catch { "?" }
Write-Output "build of commit $commit started $(Get-Date -Format s)"

if (Get-Process FLKitsManager -ErrorAction SilentlyContinue) {
    throw "FLKitsManager.exe is running: close it, then run scripts\build.ps1 again"
}

$root = (Get-Location).Path
# u2net.onnx (168 MB, not in the repository): the copy there when its SHA256 is the expected one, else rembg's
# published copy, fetched and checked (flkm\buildfiles.py); the build stops when it does not match
& $Python -m flkm.buildfiles model
if ($LASTEXITCODE -ne 0) { throw "the U2-Net model could not be fetched or checked" }

# kit_zones.png: the texture zones of kits from photos (flkm\photokit\texture.py); fm_folds.png, fm_wide_folds.png: the folds
# of Football Manager kit images (flkm\photokit\fm.py, fm_templates.py); flkm.ico: the app icon, of the exe
# and of its windows (flkm\icon.py); fantasy\data: tables and fabrics of the fantasy command (flkm\fantasy)
& $Python -m PyInstaller --noconfirm --clean --windowed --onedir --name FLKitsManager --paths $root `
    --add-data "$root\flkm\photokit\kit_zones.png;flkm\photokit" `
    --add-data "$root\flkm\photokit\fm_folds.png;flkm\photokit" `
    --add-data "$root\flkm\photokit\fm_wide_folds.png;flkm\photokit" `
    --add-data "$root\flkm\photokit\fm3d_fm27.npz;flkm\photokit" `
    --add-data "$root\flkm\photokit\fm3d_fm24.npz;flkm\photokit" `
    --add-data "$root\flkm\photokit\fm3d_to_fm27.npz;flkm\photokit" `
    --add-data "$root\flkm\photokit\models\u2net.onnx;flkm\photokit\models" `
    --add-data "$root\flkm\fantasy\data;flkm\fantasy\data" `
    --icon "$root\flkm\flkm.ico" --add-data "$root\flkm\flkm.ico;flkm" `
    --distpath "$root\build\new" --workpath "$root\build" --specpath "$root\build" "$root\flkm\__main__.py"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed (exit code $LASTEXITCODE)" }
# in place of the build before: only its own files, what the user saved beside the exe (posters) stays
& $Python -m flkm.buildfiles place build\new\FLKitsManager dist\FLKitsManager
if ($LASTEXITCODE -ne 0) { throw "the new exe could not take the place of the one before" }
if (-not (Test-Path dist\FLKitsManager\_internal\flkm\photokit\models\u2net.onnx)) {
    throw "the U2-Net model is not in the exe"
}

# the license notes: THIRD_PARTY_LICENSES.md, the terms of the kits, the license files of the packages the exe holds, the common texts
Copy-Item THIRD_PARTY_LICENSES.md, KITS_TERMS.md dist\FLKitsManager\
& $Python -m flkm.buildfiles licenses dist\FLKitsManager\licenses
if ($LASTEXITCODE -ne 0) { throw "the license files could not be collected" }
New-Item -ItemType Directory -Force dist\FLKitsManager\licenses\common | Out-Null
Copy-Item licenses\*.txt dist\FLKitsManager\licenses\common\

$env:QT_QPA_PLATFORM = "offscreen"
$p = Start-Process dist\FLKitsManager\FLKitsManager.exe -ArgumentList "--smoke-test" -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "smoke test failed: exit code $($p.ExitCode)" }
$p = Start-Process dist\FLKitsManager\FLKitsManager.exe -ArgumentList "--check-model" -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "the exe cannot open its U2-Net model: exit code $($p.ExitCode)" }

Write-Output "build of commit $commit OK $(Get-Date -Format s): dist\FLKitsManager\FLKitsManager.exe"
