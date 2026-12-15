$ErrorActionPreference = 'Stop'
$path = Join-Path $PSScriptRoot '..\outputs\redactor\start.ps1'
$ast = [System.Management.Automation.Language.Parser]::ParseFile((Resolve-Path $path),[ref]$null,[ref]$null)
$fn = $ast.Find({param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Get-InferencePlan'},$true)
. ([scriptblock]::Create($fn.Extent.Text))
foreach ($case in @(@(0,0),@(2047,0),@(2048,9),@(3000,20),@(3900,30),@(4000,99))) {
    if ((Get-InferencePlan $case[0] 2382 $true) -ne $case[1]) { throw "Unexpected layer count for $case" }
}
if ((Get-InferencePlan 3000 2382 $false) -ne 0) { throw 'Unknown model partially offloaded' }
Write-Host 'OK: CPU, mixed, GPU and custom weights'
