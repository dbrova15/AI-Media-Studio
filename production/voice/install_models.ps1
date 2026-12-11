$ErrorActionPreference = 'Stop'
$manifest = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'voices.json') -Raw | ConvertFrom-Json

function Get-Asset($repo, $revision, $path, $destination) {
    if (Test-Path -LiteralPath $destination -PathType Leaf) {
        if ((Get-Item -LiteralPath $destination).Length -gt 0) { return }
        throw "Порожній файл $destination"
    }
    $null = New-Item -ItemType Directory -Path (Split-Path -Parent $destination) -Force
    $staged = "$destination.partial"
    $url = "https://huggingface.co/$repo/resolve/$revision/$path"
    curl.exe -4 --fail --location --silent --show-error --connect-timeout 15 --max-time 240 --retry 2 --output $staged $url
    if ($LASTEXITCODE -ne 0 -or (Get-Item -LiteralPath $staged).Length -eq 0) { throw "Помилка завантаження $path" }
    [IO.File]::Move($staged, $destination)
    Write-Output $destination
}

foreach ($entry in $manifest.voices.PSObject.Properties) {
    $voice = $entry.Value
    $root = Join-Path $PSScriptRoot "models/piper/$($entry.Name)"
    foreach ($file in 'MODEL_CARD', "$($voice.model).onnx.json", "$($voice.model).onnx") {
        Get-Asset 'rhasspy/piper-voices' $manifest.piper_revision "$($voice.directory)/$file" (Join-Path $root $file)
    }
}
foreach ($file in 'README.md','config.json','model.bin','tokenizer.json','vocabulary.txt') {
    Get-Asset 'Systran/faster-whisper-base' $manifest.whisper_revision $file (Join-Path $PSScriptRoot "models/whisper-base/$file")
}
