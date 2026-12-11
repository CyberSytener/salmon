param([switch]$ConfigOnly)

$ErrorActionPreference = 'Stop'
$bundle = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$results = (New-Item -ItemType Directory -Path (Join-Path $PSScriptRoot 'Results') -Force).FullName
$cfg = Join-Path $results 'Redactor-Pilot.wsb'
$xmlBundle = [Security.SecurityElement]::Escape($bundle)
$xmlResults = [Security.SecurityElement]::Escape($results)
@"
<Configuration>
  <vGPU>Disable</vGPU>
  <Networking>Disable</Networking>
  <AudioInput>Disable</AudioInput>
  <VideoInput>Disable</VideoInput>
  <MemoryInMB>12288</MemoryInMB>
  <MappedFolders>
    <MappedFolder>
      <HostFolder>$xmlBundle</HostFolder>
      <SandboxFolder>C:\PilotBundle</SandboxFolder>
      <ReadOnly>true</ReadOnly>
    </MappedFolder>
    <MappedFolder>
      <HostFolder>$xmlResults</HostFolder>
      <SandboxFolder>C:\PilotResults</SandboxFolder>
      <ReadOnly>false</ReadOnly>
    </MappedFolder>
  </MappedFolders>
  <LogonCommand>
    <Command>cmd.exe /c C:\PilotBundle\Pilot\Copy-To-Sandbox.cmd</Command>
  </LogonCommand>
</Configuration>
"@ | Set-Content -LiteralPath $cfg -Encoding UTF8
Write-Host "Created $cfg"
if (!$ConfigOnly) { Start-Process -FilePath $cfg }
