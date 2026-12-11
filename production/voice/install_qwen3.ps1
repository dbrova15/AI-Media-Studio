param([switch]$VerifyOnly, [string]$PythonExe)

$ErrorActionPreference = 'Stop'
$studio = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$scratch = Join-Path $studio 'runs/qwen3-tts-comparison/runtime'
$environment = Join-Path $PSScriptRoot '.qwen3-tts'
$python = Join-Path $environment 'Scripts/python.exe'
$source = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'qwen3-models.json') | ConvertFrom-Json
$modelsRoot = Join-Path $PSScriptRoot 'models'
$models = Join-Path $modelsRoot 'qwen3-tts'

function Confirm-Asset($entry, [string]$path) {
    if ((Get-Item -LiteralPath $path).Length -ne $entry.size -or
        (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $entry.sha256) {
        throw "Розмір або SHA-256 не збіглися: $path"
    }
}

if (!$VerifyOnly) {
    $missing = 0L
    foreach ($kind in 'VoiceDesign', 'Base') {
        foreach ($entry in $source.$kind.files) {
            if (!(Test-Path -LiteralPath (Join-Path $models "$kind/$($entry.name)"))) {
                $missing += $entry.size
            }
        }
    }
    $reserve = if (Test-Path -LiteralPath $python) { 2GB } else { 14GB }
    $environmentDrive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($studio))
    $modelsDirectory = Get-Item -LiteralPath $modelsRoot -ErrorAction SilentlyContinue
    $modelsTarget = if ($modelsDirectory.LinkType -eq 'Junction') { $modelsDirectory.Target } else { $modelsRoot }
    $modelsDrive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($modelsTarget))
    if ($modelsDrive.Name -eq $environmentDrive.Name) {
        if ($modelsDrive.AvailableFreeSpace -lt ($missing + $reserve)) {
            throw 'Замало місця для моделей і робочих файлів Qwen3-TTS.'
        }
    } elseif ($modelsDrive.AvailableFreeSpace -lt $missing -or $environmentDrive.AvailableFreeSpace -lt $reserve) {
        throw 'Перевірте доступне місце на дисках моделей і середовища Qwen3-TTS.'
    }
    New-Item -ItemType Directory -Force -Path $scratch | Out-Null
    $previous = @{ TEMP = $env:TEMP; TMP = $env:TMP; UV_CACHE_DIR = $env:UV_CACHE_DIR }
    try {
        $env:TEMP = $scratch
        $env:TMP = $scratch
        $env:UV_CACHE_DIR = Join-Path $scratch 'uv-cache'
        if (!(Test-Path -LiteralPath $python)) {
            if ($PythonExe) { & $PythonExe -m venv --without-pip $environment }
            else { & py -3.12 -m venv --without-pip $environment }
            if ($LASTEXITCODE) { throw 'Потрібен локальний Python 3.12.' }
        }
        $lockfile = Join-Path $PSScriptRoot 'qwen3-tts.lock.txt'
        & uv pip install --python $python --index https://download.pytorch.org/whl/cu128 --index-strategy unsafe-best-match -r $lockfile
        if ($LASTEXITCODE) { throw 'Встановлення qwen-tts в ізольованому середовищі завершилося помилкою.' }
    } finally {
        foreach ($variable in $previous.Keys) {
            [Environment]::SetEnvironmentVariable($variable, $previous[$variable], 'Process')
        }
    }
}

foreach ($kind in 'VoiceDesign', 'Base') {
    foreach ($entry in $source.$kind.files) {
        $target = Join-Path $models "$kind/$($entry.name)"
        if (!(Test-Path -LiteralPath $target) -and !$VerifyOnly) {
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $target) | Out-Null
            $partial = "$target.part"
            if (!(Test-Path -LiteralPath $partial) -or (Get-Item -LiteralPath $partial).Length -ne $entry.size) {
                $curlOptions = @('--fail', '--silent', '--show-error', '--location', '--continue-at', '-', '--retry', '3',
                    '--connect-timeout', '25', '--max-time', '3600', '--output', $partial, "$($entry.uri)?download=true")
                & curl.exe @curlOptions
                if ($LASTEXITCODE) { throw "Завантаження перервано, повторний запуск докачає: $partial" }
            }
            Confirm-Asset $entry $partial
            [IO.File]::Move($partial, $target)
        }
        Confirm-Asset $entry $target
    }
    Write-Output "$kind $($source.$kind.revision): SHA-256 збіглися"
}
& $python -X utf8 -B -c "import torch; assert torch.cuda.is_available(), 'CUDA'; print(torch.__version__, torch.cuda.get_device_name(), 'BF16:', torch.cuda.is_bf16_supported())"
if ($LASTEXITCODE) { throw 'Ізольований PyTorch або CUDA недоступні.' }
