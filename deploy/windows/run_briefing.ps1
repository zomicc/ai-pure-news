$env:Z_AI_API_KEY = [Environment]::GetEnvironmentVariable('Z_AI_API_KEY','User')
$env:GITHUB_TOKEN = [Environment]::GetEnvironmentVariable('GITHUB_TOKEN','User')
$env:AIPURE_OUT = [Environment]::GetEnvironmentVariable('AIPURE_OUT','User')
$env:PYTHONIOENCODING = 'utf-8'
if (-not $env:Z_AI_API_KEY) { Write-Output 'ERR: Z_AI_API_KEY missing'; exit 1 }
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $root
python pipeline\pipeline.py
if ($LASTEXITCODE -ne 0) { Write-Output 'ERR: pipeline failed'; exit 1 }
python pipeline\agent_pipeline.py
if ($LASTEXITCODE -ne 0) { Write-Output 'ERR: agent_pipeline failed'; exit 1 }
Write-Output '=== DONE ==='
