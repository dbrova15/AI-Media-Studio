function Invoke-DeployCommand([string]$Command, [string[]]$Arguments) {
    $PSNativeCommandUseErrorActionPreference = $false
    & $Command @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Command завершився з кодом $LASTEXITCODE." }
}

function Confirm-DeployFile([string]$Path, [long]$Bytes, [string]$Sha256) {
    $file = Get-Item -LiteralPath $Path -ErrorAction SilentlyContinue
    if (!$file -or $file.PSIsContainer -or $file.Length -ne $Bytes -or
        (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ne $Sha256) {
        throw "Розмір або SHA-256 не збігається: $Path"
    }
}

function Save-DeployFile([string]$Uri, [string]$Path, [long]$Bytes, [string]$Sha256) {
    if (Test-Path -LiteralPath $Path) {
        Confirm-DeployFile $Path $Bytes $Sha256
        return
    }
    $partial = "$Path.partial"
    $null = New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path)
    if (!(Test-Path -LiteralPath $partial -PathType Leaf) -or (Get-Item -LiteralPath $partial).Length -lt $Bytes) {
        Write-Host "Завантаження $(Split-Path -Leaf $Path)"
        Invoke-DeployCommand curl.exe @('--fail', '--location', '--silent', '--show-error', '--retry', '3',
            '--connect-timeout', '20', '--speed-limit', '1024', '--speed-time', '60',
            '--continue-at', '-', '--output', $partial, $Uri)
    }
    Confirm-DeployFile $partial $Bytes $Sha256
    [IO.File]::Move($partial, $Path)
}

function Write-NewConfig([string]$Path, [string]$Value) {
    if (!(Test-Path -LiteralPath $Path)) {
        $file = [IO.File]::Open($Path, [IO.FileMode]::CreateNew)
        $writer = [IO.StreamWriter]::new($file)
        try { $writer.WriteLine($Value) } finally { $writer.Dispose() }
    }
}

function Connect-DeployDirectory([string]$Path, [string]$Target) {
    $entry = Get-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
    if ($entry) {
        if (!(Test-Path -LiteralPath $Path -PathType Container)) { throw "Очікується доступна тека: $Path" }
        return
    }
    $null = New-Item -ItemType Directory -Path $Target -Force
    $null = New-Item -ItemType Junction -Path $Path -Target $Target
}

function Expand-DeployArchive([string]$Archive, [string]$Folder, [string]$Destination, [string]$Marker) {
    if (Test-Path -LiteralPath (Join-Path $Destination $Marker) -PathType Leaf) { return }
    if (Test-Path -LiteralPath $Destination) { throw "Цільова тека вже існує, але неповна: $Destination" }
    $parent = Split-Path -Parent $Destination
    $stage = Join-Path $parent ('.extract-' + [guid]::NewGuid().ToString('N'))
    $null = New-Item -ItemType Directory -Path $stage
    Invoke-DeployCommand tar.exe @('-xf', $Archive, '-C', $stage)
    $unpacked = Join-Path $stage $Folder
    if (!(Test-Path -LiteralPath (Join-Path $unpacked $Marker) -PathType Leaf)) {
        throw "В архіві немає $Folder/$Marker. Деталі у $stage."
    }
    [IO.Directory]::Move($unpacked, $Destination)
    [IO.Directory]::Delete($stage)
}
