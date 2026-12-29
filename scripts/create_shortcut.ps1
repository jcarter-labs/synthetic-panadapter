# Create a "Synthetic Panadapter" shortcut that starts the pipx-installed app with no console.
#   powershell -ExecutionPolicy Bypass -File scripts\create_shortcut.ps1
param(
    [string]$Folder = [Environment]::GetFolderPath('Desktop'),
    [string]$Venv = "$env:LOCALAPPDATA\pipx\pipx\venvs\synthetic-panadapter"
)
$ErrorActionPreference = 'Stop'
$pythonw = Join-Path $Venv 'Scripts\pythonw.exe'
$icon = Join-Path (Split-Path $PSScriptRoot) 'src\synthetic_panadapter\app.ico'
foreach ($f in $pythonw, $icon) { if (-not (Test-Path $f)) { throw "not found: $f" } }
$path = Join-Path $Folder 'Synthetic Panadapter.lnk'
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($path)
$s.TargetPath = $pythonw
$s.Arguments = '-m synthetic_panadapter'
$s.WorkingDirectory = $env:USERPROFILE
$s.IconLocation = "$icon,0"
$s.Description = 'Band map of live CW spots from NC7J and POTA'
$s.Save()
Write-Output "created $path"
