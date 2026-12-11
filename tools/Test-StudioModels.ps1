param([ValidateSet('flux','wan','all')][string]$Family = 'all')

$ErrorActionPreference = 'Stop'
$studio = Split-Path -Parent $PSScriptRoot
$python = 'C:\Users\dbrov\AppData\Local\Programs\Python\Python312\python.exe'
$manifest = Get-Content -Raw -LiteralPath (Join-Path $studio 'studio/models.json') | ConvertFrom-Json
$modelRoot = 'D:\AI\ComfyUI_windows_portable\ComfyUI\models'
$sample = Join-Path $studio 'media/input/studio-sample.png'
$address = 'http://127.0.0.1:8188'
$server = @(Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" |
    Where-Object { $_.ExecutablePath -eq 'D:\AI\ComfyUI_windows_portable\python_embeded\python.exe' -and
        $_.CommandLine -like '*ComfyUI*main.py*--listen 127.0.0.1 --port 8188*' })
if ($server.Count -ne 1) { throw 'Потрібен один запущений процес локального ComfyUI.' }
$serverPid = $server[0].ProcessId

function Wait-ModelGroup([string]$group) {
    $required = @($manifest | Where-Object family -eq $group)
    $deadline = [DateTime]::UtcNow.AddMinutes(45)
    $reported = $false
    while ([DateTime]::UtcNow -lt $deadline) {
        $pending = @($required | Where-Object {
            $model = $_
            $file = Get-Item -LiteralPath (Join-Path $modelRoot "$($model.category)/$($model.file)") -ErrorAction SilentlyContinue
            $null -eq $file -or $file.Length -ne $model.bytes
        })
        if (!$pending) {
            foreach ($model in $required) {
                $registered = Invoke-RestMethod -Uri "$address/models/$($model.category)" -NoProxy
                if ($model.file -notin $registered) { throw "ComfyUI не бачить $($model.file)." }
            }
            return
        }
        if (!$reported) {
            Write-Output "Очікую на завершення встановлення моделей $group."
            $reported = $true
        }
        Start-Sleep -Seconds 10
    }
    throw "Минув час очікування групи $group."
}

function Invoke-Case([string]$name, [string[]]$parameters = @()) {
    $graph = Join-Path $studio "workflows/api/$name.json"
    $reportJson = & $python -X utf8 -B -m tools.benchmark $graph --server-pid $serverPid --timeout 1200 @parameters
    $status = $LASTEXITCODE
    $report = ($reportJson -join [Environment]::NewLine) | ConvertFrom-Json
    $reportJson | Write-Host
    if ($status -ne 0) {
        Write-Warning "Прогін $name завершився з помилкою, подробиці у звіті."
        return
    }
    $report.files[0]
}

Push-Location $studio
try {
    if ($Family -in 'flux','all') {
        Wait-ModelGroup 'flux'
        $flux = Invoke-Case 'flux-text-to-image'
        $null = Invoke-Case 'image-edit' @('--image', "13=$sample")
        $character = Invoke-Case 'full-body-character'
        if ($character) {
            $null = Invoke-Case 'character-pose' @('--image', "13=$character")
        }
        if ($character -and $flux) {
            $null = Invoke-Case 'multi-reference-edit' @('--image', "13=$character", '--image', "17=$flux")
        }
    }
    if ($Family -in 'wan','all') {
        Wait-ModelGroup 'wan'
        $null = Invoke-Case 'image-to-video' @('--image', "12=$sample")
        $null = Invoke-Case 'text-to-video'
    }
} finally {
    Pop-Location
}
