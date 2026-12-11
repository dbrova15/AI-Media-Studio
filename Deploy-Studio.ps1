#Requires -Version 7.0
[CmdletBinding()]
param(
    [ValidateSet('Comfy', 'Video', 'Voice', 'StableAudio', 'All')]
    [string[]]$Component = @('All'),

    [string]$RuntimeRoot,
    [string]$StorageRoot,
    [string]$ComfyArchive,
    [switch]$Plan,
    [switch]$VerifyModels
)

$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/tools/deploy/common.ps1"
. "$PSScriptRoot/tools/deploy/comfy.ps1"
. "$PSScriptRoot/tools/deploy/production.ps1"
. "$PSScriptRoot/tools/deploy/stable-audio.ps1"

function Resolve-ConfiguredPath([string]$Requested, [string]$Config, [string]$Default) {
    if (Test-Path -LiteralPath $Config -PathType Leaf) {
        $existing = [IO.Path]::GetFullPath((Get-Content -Raw -LiteralPath $Config).Trim(), $PSScriptRoot)
        if ($Requested -and [IO.Path]::GetFullPath($Requested) -ne $existing) {
            throw "У $Config уже задано $existing. Для іншого кореня використайте іншу копію студії."
        }
        return $existing
    }
    if ($Requested) { return [IO.Path]::GetFullPath($Requested) }
    return $Default
}

$parent = Split-Path -Parent $PSScriptRoot
$storageConfig = Join-Path $PSScriptRoot 'studio/storage-root.txt'
$comfyConfig = Join-Path $PSScriptRoot 'studio/comfy-root.txt'
$legacyComfy = 'D:\AI\ComfyUI_windows_portable'
$defaultComfy = if ((Test-Path -LiteralPath $storageConfig) -and (Test-Path -LiteralPath "$legacyComfy/python_embeded/python.exe")) {
    $legacyComfy
} else { Join-Path $parent 'AI Media Studio Runtime/ComfyUI_windows_portable' }

$requestedComfy = if ($RuntimeRoot) { Join-Path ([IO.Path]::GetFullPath($RuntimeRoot)) 'ComfyUI_windows_portable' }
$comfy = Resolve-ConfiguredPath $requestedComfy $comfyConfig $defaultComfy
$runtime = Split-Path -Parent $comfy
$storage = Resolve-ConfiguredPath $StorageRoot $storageConfig (Join-Path $parent 'AI Media Storage')
foreach ($path in $runtime, $storage) {
    $relative = [IO.Path]::GetRelativePath($PSScriptRoot, $path)
    if (![IO.Path]::IsPathRooted($relative) -and $relative -ne '..' -and !$relative.StartsWith('..\')) {
        if ($path -eq $storage -and $relative -eq 'media') { continue }
        throw "Вкажіть корінь поза текою коду: $path"
    }
}
$context = [pscustomobject]@{
    Repository = $PSScriptRoot
    Runtime = $runtime
    Storage = $storage
    Comfy = $comfy
    Downloads = Join-Path $runtime 'downloads'
}

$selection = if ($VerifyModels) { @('Comfy') } elseif ('All' -in $Component) {
    @('Comfy', 'Video', 'Voice', 'StableAudio')
} else { @('Comfy', 'Video', 'Voice', 'StableAudio') | Where-Object { $_ -in $Component } }

Write-Host "Компоненти $($selection -join ', ')"
Write-Host "Середовище $runtime"
Write-Host "Дані $storage"
if ($Plan) { return }
if ($VerifyModels) {
    Install-ComfyModels $context -VerifyOnly
    return
}

$commands = @()
if ('Comfy' -in $selection -or 'StableAudio' -in $selection) { $commands += @('tar.exe', 'nvidia-smi') }
if ('Comfy' -in $selection -or 'StableAudio' -in $selection -or 'Voice' -in $selection) { $commands += 'curl.exe' }
if ('StableAudio' -in $selection -or 'Voice' -in $selection) { $commands += 'uv' }
if ('StableAudio' -in $selection) { $commands += 'uvx' }
if ('Voice' -in $selection) { $commands += 'nvidia-smi' }
if ('Video' -in $selection) { $commands += @('node', 'npm.cmd') }
foreach ($command in $commands | Select-Object -Unique) {
    if (!(Get-Command $command -ErrorAction SilentlyContinue)) { throw "Потрібна системна команда $command. Дивіться INSTALLATION.md." }
}
if ('nvidia-smi' -in $commands) { Invoke-DeployCommand nvidia-smi @('-L') }
if ('Video' -in $selection) {
    Invoke-DeployCommand node @('-e', 'if (+process.versions.node.split(".")[0] < 22) process.exit(1)')
    Confirm-VideoTools
}

$null = New-Item -ItemType Directory -Force -Path $runtime, $storage
$lock = [IO.File]::Open((Join-Path $runtime '.deploy.lock'), 'OpenOrCreate', 'Write', 'None')
$environment = @{
    TEMP = Join-Path $storage 'temp/deploy'
    TMP = Join-Path $storage 'temp/deploy'
    UV_CACHE_DIR = Join-Path $storage 'cache/uv'
    UV_PYTHON_INSTALL_DIR = Join-Path $runtime 'python'
    NPM_CONFIG_CACHE = Join-Path $storage 'cache/npm'
    STUDIO_STABLE_AUDIO_RUNTIME = $env:STUDIO_STABLE_AUDIO_RUNTIME
}
$previous = @{}
try {
    foreach ($name in $environment.Keys) {
        $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
        [Environment]::SetEnvironmentVariable($name, $environment[$name], 'Process')
    }
    $null = New-Item -ItemType Directory -Force -Path $environment.TEMP
    Write-NewConfig $storageConfig $storage
    foreach ($directory in 'media', 'runs', 'voice_library', 'music_library', 'production/voice/models') {
        Connect-DeployDirectory (Join-Path $PSScriptRoot $directory) (Join-Path $storage "studio-local/$directory")
    }
    if ('Comfy' -in $selection) {
        Install-ComfyPortable $context $ComfyArchive
        Install-ComfyModels $context
        Install-ComfyWorkflows $context
    }
    Write-NewConfig $comfyConfig $comfy
    if ('Video' -in $selection) { Install-VideoDependencies $context }
    if ('Voice' -in $selection) { Install-VoiceDependencies $context }
    if ('StableAudio' -in $selection) { Install-StableAudio $context }
    Write-Host 'Розгортання вибраних компонентів завершено.'
} finally {
    foreach ($name in $previous.Keys) { [Environment]::SetEnvironmentVariable($name, $previous[$name], 'Process') }
    $lock.Dispose()
}
