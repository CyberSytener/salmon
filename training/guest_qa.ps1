param([string]$Bundle = (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Redactor Windows'))
$ErrorActionPreference = 'Stop'
if (@(Get-NetAdapter -ErrorAction SilentlyContinue).Count -or
    @(Get-NetRoute -ErrorAction SilentlyContinue | Where-Object DestinationPrefix -in '0.0.0.0/0','::/0').Count) {
    throw 'The VM must have no network adapters or default routes.'
}
$disk = Get-CimInstance Win32_LogicalDisk -Filter "VolumeName='PILOTRES'"
if (!$disk) { throw 'The PILOTRES volume is missing.' }
$results = Join-Path ($disk.DeviceID + '/') ('candidate-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory $results | Out-Null
$run = Join-Path $env:TEMP ([Guid]::NewGuid().ToString('N'))
$serial = $null
try {
    $serial = [IO.Ports.SerialPort]::new('COM1',115200)
    $serial.WriteTimeout = 2000
    $serial.Open()
} catch { $serial = $null }
function Record([string]$Message) {
    Write-Host $Message
    Add-Content -LiteralPath (Join-Path $results 'run.log') -Value $Message -Encoding UTF8
    if ($serial) { $serial.WriteLine($Message) }
}
$launcher = $null
$model = $null
try {
    Record 'Network adapters=0 default routes=0'
    Expand-Archive -LiteralPath (Join-Path $PSScriptRoot 'tools.zip') -DestinationPath $run
    foreach ($folder in 'runtime','resources') {
        New-Item -ItemType Junction -Path (Join-Path $run $folder) -Target (Join-Path $Bundle $folder) | Out-Null
    }
    Copy-Item -LiteralPath (Join-Path $Bundle 'portable.json') -Destination $run
    $manifest = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'candidate.json') -Raw | ConvertFrom-Json
    $model = Join-Path $run 'candidate.gguf'
    $destination = [IO.File]::Create($model)
    try {
        foreach ($part in $manifest.parts) {
            if ($part -notmatch '^model[.][0-9]{3}$') { throw 'Invalid model part.' }
            $inputFile = [IO.File]::OpenRead((Join-Path $PSScriptRoot $part))
            try { $inputFile.CopyTo($destination, 4MB) } finally { $inputFile.Dispose() }
        }
    } finally { $destination.Dispose() }
    $candidateHash = (Get-FileHash -LiteralPath $model).Hash.ToLowerInvariant()
    if ($candidateHash -cne $manifest.sha256 -or (Get-Item -LiteralPath $model).Length -ne $manifest.bytes) {
        throw 'Candidate hash or size differs from its manifest.'
    }
    Record "Candidate GGUF SHA256=$candidateHash"
    foreach ($port in 18869,18870) {
        if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) {
            throw "Candidate port $port is already in use."
        }
    }
    $arguments = '-NoProfile -ExecutionPolicy Bypass -File "' + (Join-Path $run 'app/start.ps1') +
        '" -CpuOnly -NoBrowser -Port 18870 -ModelPort 18869 -WeightsPath "' + $model + '" -ExpectedWeightsSha256 ' + $manifest.sha256
    $launcher = Start-Process powershell.exe -ArgumentList $arguments -WindowStyle Hidden -PassThru
    $ready = $false
    for ($attempt = 0; $attempt -lt 100 -and !$ready; $attempt++) {
        if ($launcher.HasExited) { throw 'Candidate launcher exited.' }
        try { $ready = (Invoke-RestMethod 'http://127.0.0.1:18870/api/model' -TimeoutSec 2).available } catch {}
        if (!$ready) { Start-Sleep -Seconds 1 }
    }
    if (!$ready) { throw 'The candidate model is unavailable.' }
    Record 'Candidate model ready on CPU'
    $env:REDACTOR_PILOT_URL = 'http://127.0.0.1:18870'
    $env:REDACTOR_PILOT_BUNDLE = $run
    $env:REDACTOR_PILOT_FIXTURES = Join-Path $run 'pilot-kit'
    $env:REDACTOR_PILOT_RESULTS = $results
    $env:REDACTOR_PILOT_AUTOMATIC = '1'
    $env:REDACTOR_PILOT_CHALLENGES = '1'
    & (Join-Path $run 'node.exe') (Join-Path $run 'pilot-kit/full.cjs') | ForEach-Object { Record $_ }
    $code = $LASTEXITCODE
    Record "FULL CHECK EXIT $code"
    exit $code
} catch {
    Record "FULL CHECK ERROR $($_.Exception.Message)"
    exit 1
} finally {
    if ($launcher -and !$launcher.HasExited) { taskkill.exe /PID $launcher.Id /T /F | Out-Null }
    if ($model) { Remove-Item -LiteralPath $model -Force -ErrorAction SilentlyContinue }
    if ($serial) { $serial.Dispose() }
}
