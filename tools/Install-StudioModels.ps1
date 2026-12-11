param(
    [ValidateSet('flux', 'wan', 'ace-step', 'all')]
    [string]$Family = 'all',
    [switch]$StageOnly,
    [switch]$UseSystemDns,
    [switch]$ParallelRanges,
    [switch]$UseMirror,
    [string]$ComfyRoot = 'D:\AI\ComfyUI_windows_portable',
    [string]$StagingRoot = (Join-Path $PSScriptRoot '../downloads/models'),
    [switch]$VerifyOnly
)

$ErrorActionPreference = 'Stop'
$manifest = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot '../studio/models.json') | ConvertFrom-Json
$models = @($manifest | Where-Object { (!$_.runtime -or $_.runtime -eq 'comfyui') -and ($Family -eq 'all' -or $_.family -eq $Family) })
$modelRoot = Join-Path $ComfyRoot 'ComfyUI/models'
$stagingRoot = [IO.Path]::GetFullPath($StagingRoot)
if (!$StageOnly -and !(Test-Path -LiteralPath $modelRoot -PathType Container)) {
    throw "Спочатку встановіть ComfyUI у $modelRoot."
}

$resolverArguments = @()
if ($UseSystemDns) {
    $resolverArguments = foreach ($edgeHost in 'huggingface.co','cas-bridge.xethub.hf.co') {
        $addresses = @(Resolve-DnsName -Name $edgeHost -Type A -QuickTimeout |
            Where-Object IPAddress | Select-Object -ExpandProperty IPAddress)
        if (!$addresses) { throw "Системний DNS не повернув IPv4 для $edgeHost." }
        '--resolve'
        '{0}:443:{1}' -f $edgeHost, ($addresses -join ',')
    }
}
$rangePython = Join-Path $ComfyRoot 'python_embeded/python.exe'

foreach ($model in $models) {
    $directory = Join-Path $modelRoot $model.category
    $destination = Join-Path $directory $model.file
    if (Test-Path -LiteralPath $destination) {
        if ((Get-Item -LiteralPath $destination).Length -ne $model.bytes -or
            (Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash -ne $model.sha256) {
            throw "Наявний файл має інший розмір або SHA-256, перезапис скасовано. $destination"
        }
        Write-Output "Вже перевірено $($model.file)"
        continue
    }
    if ($VerifyOnly) { throw "Відсутня модель $destination." }
    $drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($stagingRoot))
    New-Item -ItemType Directory -Force -Path $stagingRoot | Out-Null
    $staging = Join-Path $stagingRoot "$($model.file).partial"
    $partialLength = if (Test-Path -LiteralPath $staging) { (Get-Item -LiteralPath $staging).Length } else { 0 }
    if ($drive.AvailableFreeSpace -lt ([Math]::Max(0, $model.bytes - $partialLength) + 8GB)) {
        throw "Недостатньо вільного простору для $($model.file) і залишку 8 ГіБ."
    }
    if (!(Test-Path -LiteralPath $staging) -or (Get-Item -LiteralPath $staging).Length -ne $model.bytes) {
        Write-Output "Завантаження $($model.file), $($model.bytes) байтів"
        $downloadUrl = if ($UseMirror -and $model.mirror_url) { $model.mirror_url } else { $model.url + '?download=true' }
        for ($attempt = 1; $attempt -le 5; $attempt++) {
            if ($ParallelRanges) {
                & $rangePython -X utf8 -s -B (Join-Path $PSScriptRoot 'resume_model_ranges.py') $downloadUrl $staging $model.bytes @resolverArguments
            } else {
                curl.exe @resolverArguments --fail --location --silent --show-error --connect-timeout 20 --speed-time 60 --speed-limit 1024 --continue-at - --output $staging $downloadUrl
            }
            $curlStatus = $LASTEXITCODE
            $length = if (Test-Path -LiteralPath $staging) { (Get-Item -LiteralPath $staging).Length } else { 0 }
            if ($length -eq $model.bytes) { break }
            if ($length -gt $model.bytes -or $attempt -eq 5) {
                throw "Неповне завантаження $($model.file), $length байтів, код curl $curlStatus."
            }
            Write-Output "Відновлення $($model.file) з $length байтів, код curl $curlStatus."
            Start-Sleep -Seconds (2 * $attempt)
        }
    }
    if ((Get-Item -LiteralPath $staging).Length -ne $model.bytes -or
        (Get-FileHash -LiteralPath $staging -Algorithm SHA256).Hash -ne $model.sha256) {
        throw "Проміжний файл має інший розмір або SHA-256. $staging"
    }
    if ($StageOnly) {
        Write-Output "SHA-256 перевірено, підготовлено $staging"
    } else {
        New-Item -ItemType Directory -Force -Path $directory | Out-Null
        [IO.File]::Move((Get-Item -LiteralPath $staging).FullName, $destination)
        Write-Output "SHA-256 перевірено, встановлено $destination"
    }
}
