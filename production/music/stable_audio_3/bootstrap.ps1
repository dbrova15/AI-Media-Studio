param([switch] $RestoreEnvironment, [switch] $AllowNetwork, [string] $PythonExe)

$ErrorActionPreference = 'Stop'
$profile = Get-Content -Raw -LiteralPath "$PSScriptRoot/profile.json" | ConvertFrom-Json
$root = if ($env:STUDIO_STABLE_AUDIO_RUNTIME) { $env:STUDIO_STABLE_AUDIO_RUNTIME } else { 'D:/AI/stable-audio-3' }
$studio = (Resolve-Path "$PSScriptRoot/../../..").Path
$storage = (Get-Content -Raw -LiteralPath "$studio/studio/storage-root.txt").Trim()
$cache = Join-Path $storage 'cache/stable-audio-3'
$source = Join-Path $root "source/stable-audio-3-$($profile.code_revision)"
$python = Join-Path $root '.venv/Scripts/python.exe'
$managed = if ($PythonExe) { $PythonExe } else { Join-Path $root "python/cpython-$($profile.python)-windows-x86_64-none/python.exe" }
$flash = Join-Path $root 'flash_attn-2.7.4+cu128torch2.7-cp312-cp312-win_amd64.whl'

function Check-Hash($path, $hash) {
    if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $hash) {
        throw "SHA-256 не збігається для $path"
    }
}

Check-Hash "$source/uv.lock" $profile.lockfile_sha256
Check-Hash $flash '3801add90792d2b96bea83a3f405101af9f5d11cf4ea1c8a6d55927fa141a342'

if ($RestoreEnvironment) {
    $env:UV_CACHE_DIR = Join-Path $cache 'uv'
    $env:UV_PROJECT_ENVIRONMENT = Join-Path $root '.venv'
    $env:UV_LINK_MODE = 'copy'
    $env:TEMP = Join-Path $cache 'temp'
    $env:TMP = $env:TEMP
    $null = New-Item -ItemType Directory -Force -Path $env:TEMP
    $networkOptions = if (!$AllowNetwork) { @('--offline') } else { @() }
    uv sync --directory $source --python $managed @networkOptions --locked --inexact --no-dev --no-install-package torch --no-install-package torchaudio
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    uv pip install --python $python @networkOptions --no-deps "torch==$($profile.torch)" "torchaudio==$($profile.torchaudio)" --index-url 'https://download.pytorch.org/whl/cu128'
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    uv pip install --python $python @networkOptions --no-deps $flash
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}

$manifest = Get-Content -Raw -LiteralPath "$PSScriptRoot/snapshot.json" | ConvertFrom-Json
$repo = Join-Path $cache 'hub/models--stabilityai--stable-audio-3-medium'
$alias = (Get-Content -Raw -LiteralPath "$repo/refs/main").Trim()
if ($alias -ne $manifest.revision -or $alias -ne $profile.revision) { throw 'Неузгоджена ревізія medium.' }
foreach ($file in $manifest.artifacts) {
    $path = Join-Path $repo "snapshots/$alias/$($file.file)"
    if ((Get-Item -LiteralPath $path).Length -ne $file.bytes) { throw "Неузгоджений розмір $path" }
    Check-Hash $path $file.sha256
}

uv pip check --offline --no-cache --python $python
exit $LASTEXITCODE
