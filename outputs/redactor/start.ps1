param(
    [switch]$NoBrowser,
    [switch]$WithoutModel,
    [switch]$Diagnose,
    [switch]$CpuOnly,
    [string]$WeightsPath,
    [ValidatePattern('^[a-fA-F0-9]{64}$')][string]$ExpectedWeightsSha256,
    [ValidateRange(1024,65535)][int]$Port = 8770,
    [ValidateRange(1024,65535)][int]$ModelPort = 8769,
    [ValidateRange(1024,65535)][int]$EmbedPort = 8768
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$portable = Test-Path -LiteralPath (Join-Path $root 'portable.json') -PathType Leaf
if ($portable) {
    $workDir = Join-Path $root 'resources'
    $python = Join-Path $root 'runtime\python\python.exe'
    if (!$PSBoundParameters.ContainsKey('Port')) { $Port = 8870 }
    if (!$PSBoundParameters.ContainsKey('ModelPort')) { $ModelPort = 8869 }
    if (!$PSBoundParameters.ContainsKey('EmbedPort')) { $EmbedPort = 8868 }
} else {
    $workDir = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\work'))
    $python = (Get-Command python.exe -ErrorAction SilentlyContinue).Source
}
$runtime = Join-Path $workDir 'llama\llama-server.exe'
$loraWeights = Join-Path $workDir 'models\Qwen3-4B-Salmon-LoRA-Q4_K_M.gguf'
$preferredWeights = Join-Path $workDir 'models\Qwen3-4B-Q4_K_M.gguf'
$fallbackWeights = Join-Path $workDir 'models\DeepSeek-R1-0528-Qwen3-8B-Q4_K_M.gguf'
$weights = if (Test-Path -LiteralPath $loraWeights -PathType Leaf) {
    $loraWeights
} elseif (Test-Path -LiteralPath $preferredWeights -PathType Leaf) {
    $preferredWeights
} else {
    $fallbackWeights
}
$embedWeights = Join-Path $workDir 'models\Qwen3-Embedding-0.6B-Q8_0.gguf'
if ($WeightsPath) {
    $weights = (Get-Item -LiteralPath $WeightsPath -ErrorAction Stop).FullName
    if ($WithoutModel) { throw 'WeightsPath requires the model to be enabled.' }
}
$salmonPin = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'salmon-4b.json') -Raw | ConvertFrom-Json
if ($portable) {
    $portableManifest = Get-Content -LiteralPath (Join-Path $root 'portable.json') -Raw | ConvertFrom-Json
    if (!$WeightsPath -and $portableManifest.defaultModel -eq "models/$($salmonPin.file)") {
        $weights = $loraWeights
    }
}
$isSalmon = [IO.Path]::GetFileName($weights) -eq $salmonPin.file
if ((!$WithoutModel -or $Diagnose) -and ($ExpectedWeightsSha256 -or $isSalmon)) {
    $actual = (Get-FileHash -LiteralPath $weights -Algorithm SHA256).Hash
    if (($isSalmon -and $actual -ne $salmonPin.sha256) -or
        ($ExpectedWeightsSha256 -and $actual -ne $ExpectedWeightsSha256)) {
        throw 'GGUF SHA-256 mismatch.'
    }
    Write-Host "GGUF SHA-256 verified: $actual"
}
$address = "http://127.0.0.1:$Port"
$modelAddress = "http://127.0.0.1:$ModelPort"
$embedAddress = "http://127.0.0.1:$EmbedPort"
function Get-AvailableVram {
    try {
        $value = @(& nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits 2>$null)[0]
        if ($LASTEXITCODE -eq 0 -and $value -match '^\s*\d+\s*$') { return [int]$value }
    } catch {}
    return 0
}

function Get-InferencePlan([int]$FreeMiB, [int]$ModelMiB, [bool]$Salmon) {
    # Reserve headroom for the desktop and KV cache. Partial offload uses one slot.
    if ($FreeMiB -ge ($ModelMiB + 1536)) { return 99 }
    if ($Salmon -and $FreeMiB -ge 2048) {
        return [Math]::Min(30, [int][Math]::Floor(($FreeMiB - 1280) / 85))
    }
    return 0
}

$freeVram = if ($CpuOnly -or $WithoutModel) { 0 } else { Get-AvailableVram }
$modelMiB = if (Test-Path -LiteralPath $weights) { [int][Math]::Ceiling((Get-Item -LiteralPath $weights).Length / 1MB) } else { 0 }
$gpuLayers = Get-InferencePlan $freeVram $modelMiB $isSalmon
$useCpu = $gpuLayers -eq 0
if (!$WithoutModel) { Write-Host "GPU free MiB: $freeVram, local model layers on GPU: $gpuLayers (99 = all)" }
if ($Port -eq $ModelPort -or $Port -eq $EmbedPort -or $ModelPort -eq $EmbedPort) {
    throw 'The application, LLM, and embedding server require distinct ports.'
}

function Test-Listener($Port) {
    $tcp = [Net.Sockets.TcpClient]::new()
    try { $tcp.Connect('127.0.0.1', $Port); return $true }
    catch { return $false }
    finally { $tcp.Dispose() }
}

function Wait-Ready($Url, $Process, $Seconds) {
    $deadline = [DateTime]::UtcNow.AddSeconds($Seconds)
    while ([DateTime]::UtcNow -lt $deadline) {
        if ($Process.HasExited) { throw "Process stopped (exit $($Process.ExitCode))." }
        try {
            $health = Invoke-RestMethod $Url -TimeoutSec 2
            if ($health.status -eq 'ok' -or $health.app -eq 'local-redactor') { return }
        } catch {}
        Start-Sleep -Milliseconds 500
    }
    throw "Service startup timed out at $Url"
}

if ($Diagnose) {
    Write-Host "Resources: $workDir"
    $components = [ordered]@{
        'Python' = $python
        'LLM runtime' = $runtime
        'LLM weights' = $weights
        'OCR Russian' = (Join-Path $workDir 'tessdata\rus.traineddata')
        'OCR English' = (Join-Path $workDir 'tessdata\eng.traineddata')
        'OCR Norwegian' = (Join-Path $workDir 'tessdata\nor.traineddata')
        'Face detector' = (Join-Path $workDir 'media-models\yunet.onnx')
        'Plate detector' = (Join-Path $workDir 'media-models\plates.onnx')
        'FFmpeg' = (Join-Path $workDir 'ffmpeg\ffmpeg.exe')
        'FFprobe' = (Join-Path $workDir 'ffmpeg\ffprobe.exe')
    }
    $missing = $false
    foreach ($item in $components.GetEnumerator()) {
        if ($item.Value -and (Test-Path -LiteralPath $item.Value -PathType Leaf)) {
            Write-Host "[OK] $($item.Key)"
        } else {
            Write-Host "[MISSING] $($item.Key)"
            $missing = $true
        }
    }
    if ($portable) {
        $packFile = Join-Path $PSScriptRoot 'packs\no-accounting.salmonpack.json'
        if (Test-Path -LiteralPath $packFile -PathType Leaf) {
            Write-Host '[OK] Built-in Community Packs'
        } else {
            Write-Host '[MISSING] Built-in Community Packs'
            $missing = $true
        }
        $manifest = Get-Content -LiteralPath (Join-Path $root 'portable.json') -Raw | ConvertFrom-Json
        foreach ($entry in $manifest.components.PSObject.Properties) {
            $file = Get-Item -LiteralPath (Join-Path $root $entry.Name) -ErrorAction SilentlyContinue
            if (!$file -or $file.PSIsContainer -or $file.Length -ne $entry.Value.bytes) {
                Write-Host "[INCOMPLETE] $($entry.Name)"
                $missing = $true
            }
        }
        if (!$missing) { Write-Host '[OK] Portable component sizes' }
    }
    if ($python -and (Test-Path -LiteralPath $python -PathType Leaf)) {
        $depCheck = if ($portable) { 'import cryptography, cv2, numpy, pymupdf; from PIL import Image' } else { 'import cv2, numpy, pymupdf; from PIL import Image' }
        & $python -B -c $depCheck
        if ($LASTEXITCODE) {
            Write-Host '[FAILED] Python dependencies'
            $missing = $true
        } else {
            Write-Host '[OK] Python dependencies'
        }
        $diagScript = Join-Path $PSScriptRoot 'diagnose.py'
        if (Test-Path -LiteralPath $diagScript -PathType Leaf) {
            & $python -B $diagScript
            if ($LASTEXITCODE) {
                Write-Host '[FAILED] diagnose.py reported incomplete checks'
                $missing = $true
            }
        }
    }
    foreach ($servicePort in @($Port, $ModelPort)) {
        $portState = if (Test-Listener $servicePort) { 'in use' } else { 'free' }
        Write-Host "Port ${servicePort}: $portState"
    }
    if ($missing) { exit 1 }
    exit 0
}
if (Test-Listener $Port) {
    if ($WeightsPath -or $ExpectedWeightsSha256 -or ($isSalmon -and !$WithoutModel)) { throw 'Verified model launch requires a free editor port.' }
    if ((Invoke-RestMethod "$address/api/health" -TimeoutSec 2).app -ne 'local-redactor') {
        throw "Port $Port is in use."
    }
    if (!$NoBrowser) { Start-Process $address }
    exit
}
if (!$python -or !(Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Python is missing. Run the diagnostic launcher.'
}
$startupDepCheck = if ($portable) { 'import cryptography, cv2, numpy, pymupdf; from PIL import Image' } else { 'import cv2, numpy, pymupdf; from PIL import Image' }
& $python -B -c $startupDepCheck
if ($LASTEXITCODE) { throw 'Install the dependencies from requirements.txt.' }

Remove-Item Env:LLAMA_API_KEY,Env:REDACTOR_MODEL_KEY,Env:REDACTOR_EMBED_URL,Env:REDACTOR_EMBED_KEY -ErrorAction SilentlyContinue
$env:REDACTOR_RULES_ONLY = if ($WithoutModel) { '1' } else { '0' }
$env:REDACTOR_RESOURCES = $workDir
$env:REDACTOR_PORT = [string]$Port
$env:REDACTOR_MODEL_PORT = [string]$ModelPort
$env:REDACTOR_MODEL_TIMEOUT = if ($gpuLayers -lt 99) { '180' } else { '45' }
$model = $null
$embed = $null
$app = $null
try {
    if (!$WithoutModel) {
        try {
            if (Test-Listener $ModelPort) { throw "Port $ModelPort is already in use." }
            if (!(Test-Path -LiteralPath $runtime) -or !(Test-Path -LiteralPath $weights)) {
                throw 'The local LLM runtime or model is missing. Run setup_runtime.py or see README.md.'
            }
            $key = & $python -B -c 'import secrets; print(secrets.token_urlsafe(32))'
            if ($LASTEXITCODE -or !$key) { throw 'Could not create the local LLM API key.' }
            $env:LLAMA_API_KEY = $key
            $modelName = [IO.Path]::GetFileName($weights)
            Write-Host "Loading local LLM ($modelName)..."
            while ($true) {
                try {
                    $llmArgs = @(
                        '--model', ('"' + $weights + '"'), '--host', '127.0.0.1', '--port', [string]$ModelPort,
                        '--ctx-size', $(if ($gpuLayers -lt 99) { '4096' } else { '8192' }), '--n-gpu-layers', $gpuLayers,
                        '--parallel', $(if ($gpuLayers -lt 99) { '1' } else { '4' }), '--no-ui',
                        '--reasoning', 'off', '--no-warmup', '--offline', '--log-disable'
                    )
                    $model = Start-Process -FilePath $runtime -WindowStyle Hidden -PassThru -ArgumentList $llmArgs
                    Wait-Ready "$modelAddress/health" $model 60
                    break
                } catch {
                    if ($gpuLayers -eq 0) { throw }
                    if ($model -and !$model.HasExited) {
                        $model.Kill()
                        $model.WaitForExit()
                    }
                    Write-Warning "GPU startup failed. Retrying the same verified weights on CPU."
                    $gpuLayers = 0
                    $useCpu = $true
                    $env:REDACTOR_MODEL_TIMEOUT = '180'
                }
            }
            $env:REDACTOR_MODEL_KEY = $key

            if ((Test-Path -LiteralPath $embedWeights -PathType Leaf) -and !(Test-Listener $EmbedPort)) {
                Write-Host 'Loading local Qwen3-Embedding-0.6B vector server...'
                $embLayers = if (!$useCpu -and (Get-AvailableVram) -ge 2048) { '99' } else { '0' }
                $embArgs = @(
                    '--model', ('"' + $embedWeights + '"'), '--host', '127.0.0.1', '--port', [string]$EmbedPort,
                    '--embedding', '--pooling', 'last', '--ctx-size', '4096', '--ubatch-size', '1024',
                    '--n-gpu-layers', $embLayers, '--no-ui', '--no-warmup', '--offline', '--log-disable'
                )
                $embed = Start-Process -FilePath $runtime -WindowStyle Hidden -PassThru -ArgumentList $embArgs
                Wait-Ready "$embedAddress/health" $embed 30
                $env:REDACTOR_EMBED_URL = "$embedAddress/v1"
                $env:REDACTOR_EMBED_KEY = $key
            }
        } catch {
            if ($WeightsPath -or $ExpectedWeightsSha256 -or $isSalmon) { throw }
            Write-Warning "Continuing without local LLM. $($_.Exception.Message)"
            if ($model -and !$model.HasExited) { Stop-Process -Id $model.Id -ErrorAction SilentlyContinue }
            if ($embed -and !$embed.HasExited) { Stop-Process -Id $embed.Id -ErrorAction SilentlyContinue }
            $model = $null
            $embed = $null
        } finally {
            Remove-Item Env:LLAMA_API_KEY -ErrorAction SilentlyContinue
        }
    }
    $app = Start-Process -FilePath $python -WindowStyle Hidden -PassThru -ArgumentList @(
        '-B', ('"' + (Join-Path $PSScriptRoot 'server.py') + '"')
    )
    Wait-Ready "$address/api/health" $app 20
    Write-Host "Ready at $address - press Ctrl+C to stop."
    if (!$NoBrowser) { Start-Process $address }
    while (!$app.HasExited) {
        if ($model -and $model.HasExited) {
            Write-Warning 'LLM stopped. The editor remains available.'
            $model = $null
        }
        Start-Sleep -Milliseconds 500
    }
    throw 'The application process stopped.'
} finally {
    foreach ($child in @($app, $model, $embed)) {
        if ($child -and !$child.HasExited) { Stop-Process -Id $child.Id }
    }
    Remove-Item Env:LLAMA_API_KEY,Env:REDACTOR_MODEL_KEY,Env:REDACTOR_EMBED_URL,Env:REDACTOR_EMBED_KEY -ErrorAction SilentlyContinue
}
