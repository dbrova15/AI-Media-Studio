function Install-StableAudio($Context) {
    $configDir = "$($Context.Repository)/production/music/stable_audio_3"
    $profile = Get-Content -Raw -LiteralPath "$configDir/profile.json" | ConvertFrom-Json
    $manifest = Get-Content -Raw -LiteralPath "$configDir/snapshot.json" | ConvertFrom-Json
    $root = if ($env:STUDIO_STABLE_AUDIO_RUNTIME) { $env:STUDIO_STABLE_AUDIO_RUNTIME } else {
        Join-Path $Context.Runtime 'stable-audio-3'
    }
    $env:STUDIO_STABLE_AUDIO_RUNTIME = $root
    $sourceName = "stable-audio-3-$($profile.code_revision)"
    $source = Join-Path $root "source/$sourceName"
    if (!(Test-Path -LiteralPath "$source/uv.lock" -PathType Leaf)) {
        $archive = Join-Path $root "$sourceName.zip"
        $sourceUrl = "https://codeload.github.com/Stability-AI/stable-audio-3/zip/$($profile.code_revision)"
        Save-DeployFile $sourceUrl $archive 51928685 'bd0d7a018899f0bf62fdfe8b1338526a00720b8473ea0d5d89ab9cde6d8413c7'
        Expand-DeployArchive $archive $sourceName $source 'uv.lock'
    }
    $wheel = 'flash_attn-2.7.4+cu128torch2.7-cp312-cp312-win_amd64.whl'
    $wheelUrl = 'https://github.com/mjun0812/flash-attention-prebuild-wheels/releases/download/v0.4.10/' + $wheel
    Save-DeployFile $wheelUrl (Join-Path $root $wheel) 403035273 '3801add90792d2b96bea83a3f405101af9f5d11cf4ea1c8a6d55927fa141a342'

    Install-StableSnapshot $Context $manifest
    $python = Join-Path $root '.venv/Scripts/python.exe'
    $check = 'import torch, flash_attn, stable_audio_3; assert torch.__version__ == "2.7.1+cu128" and torch.cuda.is_available()'
    $installed = $false
    if (Test-Path -LiteralPath $python -PathType Leaf) {
        $null = & $python -B -c $check 2>$null
        $installed = $LASTEXITCODE -eq 0
    }
    if (!$installed) {
        $managed = Get-DeployPython $profile.python
        Invoke-DeployCommand pwsh @('-NoProfile', '-File', "$configDir/bootstrap.ps1", '-RestoreEnvironment', '-AllowNetwork', '-PythonExe', $managed)
        Invoke-DeployCommand $python @('-B', '-c', $check)
    } else {
        Invoke-DeployCommand pwsh @('-NoProfile', '-File', "$configDir/bootstrap.ps1")
    }
}

function Install-StableSnapshot($Context, $Manifest) {
    $hub = "$($Context.Storage)/cache/stable-audio-3/hub"
    $repo = Join-Path $hub ('models--' + $Manifest.repo.Replace('/', '--'))
    $snapshot = Join-Path $repo "snapshots/$($Manifest.revision)"
    $missing = @($Manifest.artifacts | Where-Object { !(Test-Path -LiteralPath (Join-Path $snapshot $_.file) -PathType Leaf) })
    $alias = Join-Path $repo "refs/$($Manifest.offline_alias)"
    if ((Test-Path -LiteralPath $alias) -and (Get-Content -Raw -LiteralPath $alias).Trim() -ne $Manifest.revision) {
        throw "Є інша ревізія Stable Audio у $alias. Вкажіть чисте сховище для цієї ревізії."
    }
    if ($missing) {
        $files = @($missing | Select-Object -ExpandProperty file)
        $options = @('--from', 'huggingface-hub==1.33.0', 'hf', 'download', $Manifest.repo) + $files +
            @('--revision', $Manifest.revision, '--cache-dir', $hub)
        Invoke-DeployCommand uvx $options
    }
    if (Test-Path -LiteralPath $alias -PathType Leaf) { return }
    foreach ($asset in $Manifest.artifacts) {
        Confirm-DeployFile (Join-Path $snapshot $asset.file) $asset.bytes $asset.sha256
    }
    $null = New-Item -ItemType Directory -Force -Path (Split-Path -Parent $alias)
    Write-NewConfig $alias $Manifest.revision
}
