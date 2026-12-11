function Get-DeployPython([string]$Version) {
    $candidate = & uv python find --no-python-downloads $Version 2>$null
    if ($LASTEXITCODE -ne 0) {
        Invoke-DeployCommand uv @('python', 'install', $Version, '--no-bin') | Out-Host
        $candidate = & uv python find --managed-python $Version
        if ($LASTEXITCODE -ne 0) { throw "Не знайдено Python $Version." }
    }
    return $candidate.Trim()
}

function Install-VideoDependencies($Context) {
    Push-Location "$($Context.Repository)/production/video"
    try {
        $installedLock = 'node_modules/.package-lock.json'
        if (!(Test-Path -LiteralPath $installedLock -PathType Leaf) -or
            (Get-Item -LiteralPath $installedLock).LastWriteTimeUtc -lt (Get-Item -LiteralPath 'package-lock.json').LastWriteTimeUtc) {
            Invoke-DeployCommand npm.cmd @('ci', '--no-audit', '--no-fund')
        }
        Invoke-DeployCommand npm.cmd @('ls', '--depth=0')
        Invoke-DeployCommand node @('--input-type=module', '-e', 'import {ensureBrowser} from "@remotion/renderer"; await ensureBrowser();')
    } finally { Pop-Location }
}

function Confirm-VideoTools {
    foreach ($name in 'ffmpeg', 'ffprobe') {
        $path = [Environment]::GetEnvironmentVariable("STUDIO_$($name.ToUpperInvariant())", 'Process')
        if (!$path) { $path = (Get-Command "$name.exe" -ErrorAction SilentlyContinue).Source }
        if (!$path) { $path = Join-Path $env:ProgramFiles "Krita (x64)/bin/$name.exe" }
        if (!(Test-Path -LiteralPath $path -PathType Leaf)) { throw "Потрібен $name. Дивіться INSTALLATION.md." }
        $arguments = if ($name -eq 'ffmpeg') { @('-hide_banner', '-encoders') } else { @('-version') }
        $result = Invoke-DeployCommand $path $arguments
        if ($name -eq 'ffmpeg' -and !($result -match '\blibopenh264\b')) {
            throw "FFmpeg не має енкодера libopenh264: $path"
        }
    }
}

function Install-VoiceDependencies($Context) {
    $voice = "$($Context.Repository)/production/voice"
    $python = Get-DeployPython '3.12.10'
    foreach ($profile in @(@{ Directory = '.piper'; Lock = 'piper-tts.lock.txt' },
                           @{ Directory = '.whisper'; Lock = 'faster-whisper.lock.txt' })) {
        $directory = Join-Path $voice $profile.Directory
        $worker = Join-Path $directory 'Scripts/python.exe'
        if (!(Test-Path -LiteralPath $worker -PathType Leaf)) {
            Invoke-DeployCommand $python @('-m', 'venv', '--without-pip', $directory)
        }
        Invoke-DeployCommand uv @('pip', 'install', '--python', $worker, '-r', (Join-Path $voice $profile.Lock))
        Invoke-DeployCommand uv @('pip', 'check', '--python', $worker)
    }
    & "$voice/install_models.ps1"
    & "$voice/install_qwen3.ps1" -PythonExe $python
    Install-Holos $Context $python
}

function Install-Holos($Context, [string]$Python) {
    $definitions = "$($Context.Repository)/tools/deploy"
    $original = "$($Context.Repository)/runs/voice-quality-comparison/local"
    $root = if ($env:STUDIO_HOLOS_ROOT) { $env:STUDIO_HOLOS_ROOT } elseif
        (Test-Path -LiteralPath "$original/holos-onnx/Scripts/python.exe" -PathType Leaf) { $original } else {
        Join-Path $Context.Runtime 'holos-tts'
    }
    $manifest = Get-Content -Raw -LiteralPath "$definitions/holos-assets.json" | ConvertFrom-Json
    foreach ($asset in $manifest.assets) {
        Save-DeployFile $asset.url (Join-Path $root $asset.path) $asset.bytes $asset.sha256
    }
    $bankPath = Join-Path $root 'holos-model/voices.npz'
    $bank = $manifest.assets | Where-Object path -eq 'cc0-voices/voices.npz'
    if (!(Test-Path -LiteralPath $bankPath)) { [IO.File]::Copy((Join-Path $root $bank.path), $bankPath) }
    Confirm-DeployFile $bankPath $bank.bytes $bank.sha256

    $archive = Join-Path $root $manifest.ipa.path
    Save-DeployFile $manifest.ipa.url $archive $manifest.ipa.bytes $manifest.ipa.sha256
    $environment = Join-Path $root 'holos-onnx'
    $worker = Join-Path $environment 'Scripts/python.exe'
    if (!(Test-Path -LiteralPath $worker -PathType Leaf)) {
        Invoke-DeployCommand $Python @('-m', 'venv', '--without-pip', $environment)
    }
    Invoke-DeployCommand uv @('pip', 'install', '--python', $worker, '-r', "$definitions/holos.lock.txt", $archive)
    Invoke-DeployCommand $worker @('-B', '-c', 'import holos_onnx, ipa_uk, onnxruntime')
}
