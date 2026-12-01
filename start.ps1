# Run from the source folder. The official Codex client manages its own login.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
# setup-reference-browser.ps1 installs the optional component inside this project.
$referenceDependencies = Join-Path $PSScriptRoot 'build/python-deps'
if (Test-Path -LiteralPath $referenceDependencies) {
    $env:PYTHONPATH = $referenceDependencies + [IO.Path]::PathSeparator + $env:PYTHONPATH
    $env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $PSScriptRoot 'build/browsers'
}
python app.py @args
