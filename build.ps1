param(
    [ValidateSet('both', 'android', 'windows', 'test')]
    [string] $Target = 'both',
    [switch] $SkipSetup
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8 = '1'
function Assert-HexagramStep([string]$Name) {
    if ($LASTEXITCODE -ne 0) { throw "$Name failed with exit code $LASTEXITCODE" }
}
if (-not $SkipSetup) {
    if (-not (Test-Path '.venv\Scripts\python.exe')) {
        py -3.11 -m venv .venv
        Assert-HexagramStep 'Python environment'
    }
    & .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    Assert-HexagramStep 'Python dependencies'
    npm.cmd ci --no-fund --no-audit
    Assert-HexagramStep 'UI dependencies'
}
$python = (Resolve-Path '.venv\Scripts\python.exe').Path
$env:PY311 = $python
node tools/ui.cjs
Assert-HexagramStep 'UI bundle'
& $python tools/notices.py
Assert-HexagramStep 'Third-party notices'
New-Item -ItemType Directory -Force -Path 'dist' | Out-Null
if ($Target -eq 'test') {
    & $python -m pytest -q
    Assert-HexagramStep 'Unit tests'
    & $python tests/audio_native.py
    Assert-HexagramStep 'Native P2P keys'
    node tests/ui.cjs
    Assert-HexagramStep 'UI tests'
    & $python tests/windows.py
    Assert-HexagramStep 'Windows host tests'
}
if ($Target -in 'windows','both') {
    & $python -m PyInstaller --noconfirm --distpath 'dist/0.5.0' --windowed --onedir --name Hexagram --paths core --icon ui/hexagram.ico --add-data 'web/index.html;web' --add-data 'ui/hexagram.ico;ui' --hidden-import win32timezone desktop.py
    Assert-HexagramStep 'Windows bundle'
    Copy-Item -LiteralPath 'web/THIRD_PARTY.txt','README.md' -Destination 'dist/0.5.0/Hexagram' -Force
    Copy-Item -LiteralPath 'docs' -Destination 'dist/0.5.0/Hexagram' -Recurse -Force
    New-Item -ItemType Directory -Force -Path 'dist/0.5.0/Hexagram/ui' | Out-Null
    Copy-Item -LiteralPath 'ui/rain.webp' -Destination 'dist/0.5.0/Hexagram/ui' -Force
    Compress-Archive -Path 'dist/0.5.0/Hexagram' -DestinationPath 'dist/Hexagram-Windows-x64.zip' -Force
}
if ($Target -in 'android','both') {
    & $python -m pip wheel --no-deps pyaes==1.6.1 -w android/build/wheels
    Assert-HexagramStep 'Android wheels'
    Push-Location android
    try {
        .\gradlew.bat :app:assembleLocal :app:assemblePortable --console plain
        Assert-HexagramStep 'Android bundle'
    } finally { Pop-Location }
    Copy-Item -LiteralPath 'android/app/build/outputs/apk/portable/app-portable.apk' -Destination 'dist/Hexagram-Android-portable.apk' -Force
    Copy-Item -LiteralPath 'android/app/build/outputs/apk/local/app-local.apk' -Destination 'dist/Hexagram-Android.apk' -Force
}
