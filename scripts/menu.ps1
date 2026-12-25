<#
.SYNOPSIS
  The everyday things, as a numbered list: no command to remember or type.

.DESCRIPTION
  Opened by UniNotifier.bat in the project folder, and by the UniNotifier icon the installer puts on the desktop.
#>
$ErrorActionPreference = 'Continue'
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root '.venv\Scripts\python.exe'
Set-Location $Root

function Script([string]$name, [string[]]$arguments) {
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot $name) @arguments
}
function Restart { Script 'setup_tasks.ps1' @('-SkipCheck') }

if (-not (Test-Path $Python)) {
    Write-Host 'UniNotifier is not installed here yet: double-click install.bat first.' -ForegroundColor Yellow
    Read-Host 'Press Enter to close'
    return
}

while ($true) {
    Write-Host ''
    Write-Host 'UniNotifier - what do you want to do?' -ForegroundColor Cyan
    Write-Host '  1  Connect a phone (or another device)'
    Write-Host '  2  Check that everything works'
    Write-Host '  3  I changed my university password'
    Write-Host '  4  Change my settings (portal login, phone, online check-in)'
    Write-Host '  5  Restart UniNotifier'
    Write-Host '  6  Stop UniNotifier from running on this PC'
    Write-Host '  0  Close'
    switch ("$(Read-Host 'Type a number and press Enter')".Trim()) {
        '1' { & $Python -m uninotifier.tools.finish pair }
        '2' { & $Python -m uninotifier.doctor }
        '3' { & $Python -m uninotifier.setup --account; if ($LASTEXITCODE -eq 0) { Restart } }
        '4' { & $Python -m uninotifier.setup; if ($LASTEXITCODE -eq 0) { Restart } }
        '5' { Restart }
        '6' {
            if ((Read-Host 'Nothing will be checked or sent any more. Sure? [y/N]') -match '^\s*[yY]') {
                Script 'remove_tasks.ps1' @()
                Write-Host 'To start it again, choose 5.'
            }
        }
        '0' { return }
    }
}
