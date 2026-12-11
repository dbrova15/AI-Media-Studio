$ErrorActionPreference = 'Stop'
$webui = 'D:\AI\stable-diffusion-webui'
$port = 7863
$root = Join-Path (Split-Path -Parent $PSScriptRoot) "runs/a1111-$([DateTime]::UtcNow.ToString('yyyyMMdd-HHmmss'))"
$root = (New-Item -ItemType Directory -Path $root).FullName
$data = (New-Item -ItemType Directory -Path (Join-Path $root 'data')).FullName
$model = Join-Path $webui 'models/Stable-diffusion/dreamshaper_8.safetensors'
$tracked = @('config.json', 'ui-config.json', 'styles.csv') |
    ForEach-Object { Join-Path $webui $_ } | Where-Object { Test-Path -LiteralPath $_ }
$before = $tracked | Get-FileHash -Algorithm SHA256
$outputsBefore = @(Get-ChildItem -LiteralPath (Join-Path $webui 'outputs') -File -Recurse).Count
$address = "http://127.0.0.1:$port"
$existing = [Net.Sockets.TcpClient]::new()
try {
    try { $existing.Connect('127.0.0.1', $port) } catch [Net.Sockets.SocketException] {}
    if ($existing.Connected) { throw "Тестовий порт $port вже зайнятий." }
} finally {
    $existing.Dispose()
}

$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:GRADIO_ANALYTICS_ENABLED = 'False'
$env:HF_HOME = Join-Path $root 'hf-cache'
$clipId = 'models--openai--clip-vit-large-patch14'
$clipCache = Join-Path $env:USERPROFILE ".cache/huggingface/hub/$clipId"
$reference = Join-Path $clipCache 'refs/main'
if (!(Test-Path -LiteralPath $reference)) { throw "Відсутній наявний кеш токенізатора $clipCache." }
$revision = (Get-Content -Raw -LiteralPath $reference).Trim()
if ($revision -notmatch '^[0-9a-f]{40}$') { throw 'Некоректна ревізія токенізатора CLIP.' }
$targetCache = Join-Path $env:HF_HOME "hub/$clipId"
$targetRefs = (New-Item -ItemType Directory -Path (Join-Path $targetCache 'refs')).FullName
$targetSnapshot = (New-Item -ItemType Directory -Path (Join-Path $targetCache "snapshots/$revision")).FullName
Copy-Item -LiteralPath $reference -Destination $targetRefs
foreach ($name in 'config.json','merges.txt','special_tokens_map.json','tokenizer_config.json','vocab.json') {
    Copy-Item -LiteralPath (Join-Path $clipCache "snapshots/$revision/$name") -Destination $targetSnapshot
}
$flags = @(
    '-B', 'launch.py', '--skip-prepare-environment', '--skip-version-check',
    '--no-download-sd-model', '--do-not-download-clip', '--disable-all-extensions',
    '--disable-console-progressbars', '--nowebui', '--server-name', '127.0.0.1',
    '--port', $port, '--data-dir', ('"' + $data + '"'), '--ckpt', ('"' + $model + '"')
)
$processOptions = @{
    FilePath = Join-Path $webui 'venv/Scripts/python.exe'
    ArgumentList = $flags
    WorkingDirectory = $webui
    WindowStyle = 'Hidden'
    RedirectStandardOutput = Join-Path $root 'stdout.log'
    RedirectStandardError = Join-Path $root 'stderr.log'
    PassThru = $true
}
$process = Start-Process @processOptions

try {
    $deadline = [DateTime]::UtcNow.AddSeconds(150)
    do {
        if ($process.HasExited) { throw "AUTOMATIC1111 завершився, код $($process.ExitCode). Журнал $root" }
        try {
            $models = Invoke-RestMethod -Uri "$address/sdapi/v1/sd-models" -NoProxy -TimeoutSec 3
            break
        } catch {
            Start-Sleep -Seconds 2
        }
    } while ([DateTime]::UtcNow -lt $deadline)
    if (-not ($models | Where-Object model_name -eq 'dreamshaper_8')) {
        throw "API не показав DreamShaper 8. Журнал $root"
    }
    $body = @{
        prompt = 'A studio photograph of a blue ceramic mug on a light grey plinth'
        negative_prompt = 'blurred, text, watermark'
        width = 384
        height = 384
        steps = 6
        seed = 371920
        sampler_name = 'Euler'
        send_images = $true
        save_images = $false
    }
    $timer = [Diagnostics.Stopwatch]::StartNew()
    $request = @{
        Method = 'Post'
        Uri = "$address/sdapi/v1/txt2img"
        NoProxy = $true
        TimeoutSec = 180
        ContentType = 'application/json'
        Body = $body | ConvertTo-Json
    }
    $response = Invoke-RestMethod @request
    $timer.Stop()
    $target = Join-Path $root 'dreamshaper-a1111.png'
    $bytes = [Convert]::FromBase64String($response.images[0])
    if ([Convert]::ToHexString($bytes[0..7]) -ne '89504E470D0A1A0A') { throw 'API не повернув PNG.' }
    [IO.File]::WriteAllBytes($target, $bytes)
    [pscustomobject]@{ file=$target; seconds=[math]::Round($timer.Elapsed.TotalSeconds, 2); bytes=$bytes.Length } |
        ConvertTo-Json | Set-Content -Encoding utf8 -LiteralPath (Join-Path $root 'result.json')
    Get-Content -LiteralPath (Join-Path $root 'result.json')
} finally {
    if (!$process.HasExited) {
        taskkill.exe /PID $process.Id /T /F | Out-Null
        $process.WaitForExit(10000) | Out-Null
    }
    $after = $tracked | Get-FileHash -Algorithm SHA256
    $outputsAfter = @(Get-ChildItem -LiteralPath (Join-Path $webui 'outputs') -File -Recurse).Count
    if ((Compare-Object $before $after -Property Path,Hash) -or $outputsBefore -ne $outputsAfter) {
        throw 'Змінився хеш вихідних конфігурацій або кількість оригінальних результатів.'
    }
    Write-Output "Конфігурації та кількість наявних результатів перевірено ($outputsAfter файлів). Журнал $root"
}
