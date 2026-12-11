function Install-ComfyPortable($Context, [string]$Archive) {
    $root = $Context.Comfy
    if (!(Test-Path -LiteralPath "$root/python_embeded/python.exe" -PathType Leaf)) {
        $bytes = 2107960067L
        $hash = '8ab3f3f22161689436befe60fcc127a306577ab4eec3b524d0ef6ecd1aed8153'
        if (!$Archive) {
            $local = Join-Path $Context.Repository 'downloads/ComfyUI-v0.47.0-windows-nvidia.7z'
            $Archive = if (Test-Path -LiteralPath $local -PathType Leaf) { $local } else {
                $file = Join-Path $Context.Downloads 'ComfyUI-v0.47.0-windows-nvidia.7z'
                $url = 'https://github.com/Comfy-Org/ComfyUI/releases/download/v0.47.0/ComfyUI_windows_portable_nvidia.7z'
                Save-DeployFile $url $file $bytes $hash
                $file
            }
        }
        Confirm-DeployFile $Archive $bytes $hash
        Expand-DeployArchive $Archive 'ComfyUI_windows_portable' $root 'ComfyUI/comfyui_version.py'
    }
    if (!(Test-Path -LiteralPath "$root/python_embeded/python.exe" -PathType Leaf) -or
        !(Select-String -LiteralPath "$root/ComfyUI/comfyui_version.py" -SimpleMatch '__version__ = "0.47.0"' -Quiet)) {
        throw "Потрібна portable-збірка ComfyUI 0.47.0. Перевірте $root."
    }
}

function Install-ComfyModels($Context, [switch]$VerifyOnly) {
    $bytes = 2132625894L
    $hash = '879db523c30d3b9017143d56705015e15a2cb5628762c11d086fed9538abd7fd'
    $name = 'dreamshaper_8.safetensors'
    $original = "D:/AI/stable-diffusion-webui/models/Stable-diffusion/$name"
    $config = "$($Context.Repository)/studio/extra_model_paths.yaml"
    $usingOriginal = (Test-Path -LiteralPath $original -PathType Leaf) -and
        (Test-Path -LiteralPath $config -PathType Leaf) -and
        (Select-String -LiteralPath $config -Pattern '^\s*base_path:\s*D:/AI/stable-diffusion-webui\s*$' -Quiet)
    $destination = "$($Context.Comfy)/ComfyUI/models/checkpoints/$name"
    if ($usingOriginal) { Confirm-DeployFile $original $bytes $hash }
    elseif ($VerifyOnly) { Confirm-DeployFile $destination $bytes $hash }
    else {
        $url = 'https://huggingface.co/Yntec/Dreamshaper8/resolve/168e586e8fceab8c11d45574b4d25b1bb9717a29/dreamshaper_8.safetensors'
        Save-DeployFile $url $destination $bytes $hash
    }
    Write-Host "SHA-256 перевірено для $name"
    & "$($Context.Repository)/tools/Install-StudioModels.ps1" -ComfyRoot $Context.Comfy `
        -StagingRoot (Join-Path $Context.Downloads 'models') -VerifyOnly:$VerifyOnly
}

function Install-ComfyWorkflows($Context) {
    $destination = Join-Path $Context.Repository 'media/user/default/workflows/AI Media Studio'
    $null = New-Item -ItemType Directory -Force -Path $destination
    foreach ($workflow in Get-ChildItem -LiteralPath "$($Context.Repository)/workflows/ui" -File -Filter '*.json') {
        $target = Join-Path $destination $workflow.Name
        if (!(Test-Path -LiteralPath $target)) { [IO.File]::Copy($workflow.FullName, $target) }
    }
}
