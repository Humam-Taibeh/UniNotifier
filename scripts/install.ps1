<#
.SYNOPSIS
  Installs UniNotifier on this PC: Python environment, packages, browser, and your settings files.

.DESCRIPTION
  What install.bat runs when you double-click it. Step by step:

    1. finds Python 3.11 or newer (and offers to install it when there is none)
    2. creates the project's private Python environment (.venv) - or reuses it
    3. installs the exact package versions from requirements.txt, then UniNotifier itself
    4. downloads the headless Chromium browser used to sign in to Moodle
    5. asks you four short questions and writes your settings (.env) itself - no file
       to edit (python -m uninotifier.setup); settings already filled in are kept, and
       a phone step that was not finished is done again
    6. runs the doctor, which checks everything and says what is left to do
    7. offers to finish: sign in to Moodle, make the first check, and switch on the two
       scheduled tasks - or prints those three commands for later

  Your timetable needs no file: the bot reads it from the registration portal.
  A wrong e-mail or password is asked for again, right here.
  Safe to run again at any time: nothing you filled in is ever replaced.

.PARAMETER Python
  Use this python.exe to create the environment instead of searching for one.

.PARAMETER NoEditor
  Ask nothing (for automated runs): .env is made from .env.example, to be filled in later.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\install.ps1
#>
[CmdletBinding()]
param(
    [string]$Python,
    [switch]$NoEditor
)
$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $PSScriptRoot
$Venv = Join-Path $Root '.venv'
$VenvPython = Join-Path $Venv 'Scripts\python.exe'
$MinVersion = [version]'3.11'

function Step([string]$text) { Write-Host ''; Write-Host "==> $text" -ForegroundColor Cyan }
function Ok([string]$text) { Write-Host "[ OK ] $text" -ForegroundColor Green }
$script:StoppedBot = $false
function ResumeBot {
    if ($script:StoppedBot) { Start-ScheduledTask -TaskName 'UniNotifier_BotListener' -ErrorAction SilentlyContinue }
    $script:StoppedBot = $false
}
function Fail([string]$message, [string]$fix) {
    ResumeBot
    Write-Host ''
    Write-Host "[FAIL] $message" -ForegroundColor Red
    if ($fix) { Write-Host "       -> $fix" -ForegroundColor Yellow }
    exit 1
}
function Run([string]$what, [string]$exe, [string[]]$arguments) {
    & $exe @arguments
    if ($LASTEXITCODE -ne 0) { Fail "$what failed (exit code $LASTEXITCODE)" 'check your internet connection and run the installer again' }
}

# A usable Python's version, or $null when the command is missing, broken, the Microsoft Store placeholder, 32-bit
# (some packages are not published for it), or Anaconda's (its environments fail outside Anaconda's own window).
function VersionOf([string]$exe, [string[]]$prefix) {
    try {
        $out = & $exe @prefix -c "import os, sys, ssl, venv; (sys.maxsize > 2**32 and not os.path.isdir(os.path.join(sys.base_prefix, 'conda-meta'))) or sys.exit(1); print('%d.%d.%d' % sys.version_info[:3])" 2>$null
        if ($LASTEXITCODE -eq 0 -and $out -match '^\d+\.\d+\.\d+$') { return [version]$out }
    } catch { }
    return $null
}

Write-Host 'UniNotifier installer'
Write-Host "Project: $Root"
Set-Location $Root
if ($Root -match '\\OneDrive( - [^\\]+)?\\') {
    # a synced folder can make .venv's files cloud-only and locks data\ files while they upload
    Write-Host ''
    Write-Host '[WARN] This folder is inside OneDrive. UniNotifier works best outside it:' -ForegroundColor Yellow
    Write-Host "       -> move the whole folder to $HOME and run install.bat there" -ForegroundColor Yellow
}

# The python.org folders, for an install that left "Add python.exe to PATH" unticked; then the
# py launcher and whatever "python" is on PATH come first.
function FindPython {
    foreach ($candidate in @(@{ Exe = 'py'; Prefix = @('-3') }, @{ Exe = 'python'; Prefix = @() })) {
        if (-not (Get-Command $candidate.Exe -ErrorAction SilentlyContinue)) { continue }
        $v = VersionOf $candidate.Exe $candidate.Prefix
        if ($v -and $v -ge $MinVersion) { return $candidate + @{ Version = $v } }
    }
    $best = $null
    $folders = @("$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe", "$env:ProgramFiles\Python3*\python.exe")
    foreach ($exe in (Get-ChildItem $folders -ErrorAction SilentlyContinue)) {
        $v = VersionOf $exe.FullName @()
        if ($v -and $v -ge $MinVersion -and (-not $best -or $v -gt $best.Version)) {
            $best = @{ Exe = $exe.FullName; Prefix = @(); Version = $v }
        }
    }
    return $best
}

# True when the setting has a value in .env.
function HasSetting([string]$name) {
    & $VenvPython -c "import sys; from uninotifier import envcheck; sys.exit(0 if envcheck.value(sys.argv[1]) else 1)" $name
    return $LASTEXITCODE -eq 0
}

function Yes([string]$question) { return (Read-Host "$question [Y/n]") -notmatch '^\s*[nN]' }

# The desktop icon: a tiny file that opens the menu. Not a shortcut: Windows cannot save one into a folder whose
# name is in another alphabet. chcp makes cmd read such a path.
function AddDesktopIcon {
    try {
        $desktop = [Environment]::GetFolderPath('Desktop')
        $text = "@echo off`r`nchcp 65001 >nul`r`ncall `"$(Join-Path $Root 'UniNotifier.bat')`"`r`n"
        [IO.File]::WriteAllText((Join-Path $desktop 'UniNotifier.cmd'), $text, (New-Object Text.UTF8Encoding($false)))
        Ok 'A UniNotifier icon is on your desktop: connect a phone, check, change your password, stop'
    } catch {
        Write-Host "[WARN] No desktop icon could be made: double-click UniNotifier.bat in $Root instead." -ForegroundColor Yellow
    }
}

# -- 1. Python ---------------------------------------------------------------------------------
Step 'Looking for Python 3.11 or newer'
$base = $null
if ($Python) {
    $v = VersionOf $Python @()
    if (-not $v -or $v -lt $MinVersion) { Fail "$Python is not a 64-bit Python 3.11 or newer" }
    $base = @{ Exe = $Python; Prefix = @(); Version = $v }
} else {
    $base = FindPython
}
if (-not $base -and -not $NoEditor -and (Get-Command winget -ErrorAction SilentlyContinue)) {
    Write-Host 'Python 3.11 or newer is not on this PC yet.'
    if (Yes 'Install Python 3.13 now (from Microsoft''s package list, for your account)?') {
        & winget install -e --id Python.Python.3.13 --scope user --accept-package-agreements --accept-source-agreements
        $base = FindPython
    }
}
if (-not $base) {
    Fail '64-bit Python 3.11 or newer was not found' ('install it from https://www.python.org/downloads/ (the Python install manager, ' +
         'or the classic installer with "Add python.exe to PATH" ticked) or run:  winget install -e --id Python.Python.3.13  - ' +
         'then run this installer again')
}
Ok "Python $($base.Version)"

# -- 2. the project's environment --------------------------------------------------------------
Step 'Preparing the private Python environment (.venv)'
# a window closed while it was being made leaves a python.exe with no pip: made again
$whole = $false
if ((Test-Path $VenvPython) -and (VersionOf $VenvPython @())) {
    try { & $VenvPython -m pip --version 2>$null | Out-Null; $whole = $LASTEXITCODE -eq 0 } catch { }
}
if ($whole) {
    Ok '.venv already exists - reusing it'
} else {
    if (Test-Path $Venv) {                                       # a broken, half-made or unusable one
        # installed before and running: the bot and the check hold its files
        foreach ($name in 'UniNotifier', 'UniNotifier_BotListener') {
            $task = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
            if ($task -and $task.State -eq 'Running' -and $task.Actions[0].WorkingDirectory -eq $Root) {
                Stop-ScheduledTask -TaskName $name
                if ($name -eq 'UniNotifier_BotListener') { $script:StoppedBot = $true }
                Start-Sleep -Seconds 2
            }
        }
        try { Remove-Item -Recurse -Force $Venv } catch {
            Fail 'The old Python environment (.venv) could not be removed' 'restart the PC, then double-click install.bat again'
        }
    }
    Run 'Creating .venv' $base.Exe ($base.Prefix + @('-m', 'venv', $Venv))
    Ok '.venv created'
}

# -- 3. packages -------------------------------------------------------------------------------
# installed before and running: the bot holds files an updated package must replace
$running = Get-ScheduledTask -TaskName 'UniNotifier_BotListener' -ErrorAction SilentlyContinue
if ($running -and $running.State -eq 'Running' -and $running.Actions[0].WorkingDirectory -eq $Root) {
    Stop-ScheduledTask -TaskName 'UniNotifier_BotListener'
    $script:StoppedBot = $true
}
Step 'Installing the packages (a few minutes the first time)'
Run 'Updating pip' $VenvPython @('-m', 'pip', 'install', '--upgrade', 'pip', '--quiet', '--disable-pip-version-check')
Run 'Installing requirements.txt' $VenvPython @('-m', 'pip', 'install', '-r', 'requirements.txt', '--quiet', '--disable-pip-version-check')
Run 'Installing UniNotifier' $VenvPython @('-m', 'pip', 'install', '--no-deps', '-e', '.', '--quiet', '--disable-pip-version-check')
Ok 'Packages installed'

# -- 4. browser --------------------------------------------------------------------------------
Step 'Downloading the Chromium browser (about 150 MB the first time)'
Run 'Installing Chromium' $VenvPython @('-m', 'playwright', 'install', 'chromium')
Ok 'Chromium installed'
ResumeBot

# -- 5. your settings --------------------------------------------------------------------------
Step 'Your settings'
$EnvFile = Join-Path $Root '.env'
if ($NoEditor) {
    # an automated run: nothing is asked, the file is made from the example to be filled in later
    if (Test-Path $EnvFile) {
        Ok '.env already exists - kept as it is'
    } else {
        Copy-Item (Join-Path $Root '.env.example') $EnvFile
        Ok '.env created from .env.example'
    }
} else {
    # everything the program needs is already there? then nothing is asked again
    & $VenvPython -c "import sys; from uninotifier import envcheck; sys.exit(1 if envcheck.problems() else 0)"
    if ($LASTEXITCODE -eq 0) {
        Ok '.env is already filled in - kept as it is (change it with: .venv\Scripts\python -m uninotifier.setup)'
        if (-not (HasSetting 'WEB_HOST')) {
            Write-Host ''
            Write-Host 'The phone step is not finished yet - doing it now:'
            & $VenvPython -m uninotifier.setup --app --from-installer
        }
    } else {
        Write-Host ''
        & $VenvPython -m uninotifier.setup
        if ($LASTEXITCODE -ne 0) { Fail 'The setup was not finished' 'double-click install.bat again to go on - nothing is lost' }
    }
}

# -- 6. check ----------------------------------------------------------------------------------
Step 'Checking the setup (python -m uninotifier.doctor)'
Write-Host ''
& $VenvPython -m uninotifier.doctor
$healthy = $LASTEXITCODE -eq 0

# -- 7. finish: sign in, the first check, the scheduled tasks -----------------------------------
if ($healthy -and -not $NoEditor) {
    Write-Host ''
    if (Yes 'Sign in to Moodle and switch UniNotifier on now?') {
        Step 'Signing in to Moodle (a browser window opens - approve Microsoft on your phone if it asks)'
        $stopped = 'double-click install.bat again to go on - nothing is lost'
        for ($try = 1; ; $try++) {
            & $VenvPython -m uninotifier.tools.login_refresh
            $signed = $LASTEXITCODE
            if ($signed -eq 4) {                    # changed in the window: the saved one is out of date
                Write-Host ''
                Write-Host 'Type your NEW password here too, so UniNotifier can sign in by itself later.'
                & $VenvPython -m uninotifier.setup --account
            }
            if ($signed -eq 0 -or $signed -eq 4) { break }
            $refused = $signed -eq 2                # the e-mail or the password was not accepted
            if ($try -ge 3) { Fail 'The Moodle sign-in did not finish' $stopped }
            Write-Host ''
            if ($refused) {
                if (-not (Yes 'Type your university e-mail and password again?')) { Fail 'The Moodle sign-in did not finish' $stopped }
                & $VenvPython -m uninotifier.setup --account
            } elseif (-not (Yes 'Try the sign-in again?')) {
                Fail 'The Moodle sign-in did not finish' $stopped
            }
        }
        Step 'The first check: it records what is on Moodle now, quietly (a minute or two)'
        & $VenvPython (Join-Path $Root 'monitor.py')
        if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne 3) {      # 3: a check is already running (installed before)
            Write-Host '[WARN] The first check did not finish. It runs again by itself, and the app tells you if' -ForegroundColor Yellow
            Write-Host '       something is wrong (the details are in data\logs\monitor.log).' -ForegroundColor Yellow
        }
        & $VenvPython -m uninotifier.tools.finish timetable
        Step 'Switching it on (two Windows scheduled tasks - no administrator rights needed)'
        & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'setup_tasks.ps1') -SkipCheck
        if ($LASTEXITCODE -ne 0) { Fail 'The scheduled tasks could not be registered' 'run it by hand: powershell -ExecutionPolicy Bypass -File scripts\setup_tasks.ps1' }
        AddDesktopIcon
        Step 'Your phone and this PC'
        & $VenvPython -m uninotifier.tools.finish phone
        Write-Host ''
        if (HasSetting 'WEB_HOST') {
            Write-Host '===================================================================================' -ForegroundColor Green
            Write-Host 'UniNotifier is running. Everything it finds reaches the app on your phone.' -ForegroundColor Green
            if (HasSetting 'PORTAL_USERNAME') {
                Write-Host 'Your timetable is in the app''s Updates (when it was not read just now, it arrives by itself).' -ForegroundColor Green
            }
            Write-Host 'Keep this PC on and awake: while it sleeps, nothing is checked.' -ForegroundColor Green
            Write-Host '===================================================================================' -ForegroundColor Green
        } else {
            Write-Host '===================================================================================' -ForegroundColor Yellow
            Write-Host 'UniNotifier is running, but your phone cannot reach it yet.' -ForegroundColor Yellow
            Write-Host 'Double-click install.bat again to finish the phone step.' -ForegroundColor Yellow
            Write-Host '===================================================================================' -ForegroundColor Yellow
        }
        exit 0
    }
}

Write-Host ''
Write-Host '==================================================================================='
if ($healthy) {
    Write-Host 'Installed. Three commands are left (README, Installing by hand, e.):' -ForegroundColor Green
} else {
    Write-Host 'Installed - fix the [FAIL] lines above, then check again with:' -ForegroundColor Yellow
    Write-Host '  .venv\Scripts\python -m uninotifier.setup      answer the questions again'
    Write-Host '  .venv\Scripts\python -m uninotifier.doctor'
    Write-Host ''
    Write-Host 'After that, three commands are left (README, Installing by hand, e.):'
}
Write-Host '  (type them in PowerShell in this folder: in File Explorer, type powershell in the address bar)'
Write-Host '  .venv\Scripts\python -m uninotifier.tools.login_refresh      sign in to Moodle once'
Write-Host '  .venv\Scripts\python monitor.py                              the first, quiet check'
Write-Host '  powershell -ExecutionPolicy Bypass -File scripts\setup_tasks.ps1   run it automatically'
Write-Host '==================================================================================='
exit 0
