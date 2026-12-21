$ErrorActionPreference = 'Stop'
& "$PSScriptRoot/../.venv/Scripts/python.exe" "$PSScriptRoot/build_tinyasr.py"
exit $LASTEXITCODE
