# Optional desktop companion; shares the existing ArtFlow service when available.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$desktopDependencies = Join-Path $PSScriptRoot 'build/python-deps'
if (Test-Path -LiteralPath $desktopDependencies) {
    $env:PYTHONPATH = $desktopDependencies + [IO.Path]::PathSeparator + $env:PYTHONPATH
}
$desktopPython = (Get-Command python -ErrorAction Stop).Source
$desktopWindowless = Join-Path (Split-Path $desktopPython) 'pythonw.exe'
if (Test-Path -LiteralPath $desktopWindowless) {
    & $desktopWindowless desktop.py @args
} else {
    & $desktopPython desktop.py @args
}
