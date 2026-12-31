<#
.SYNOPSIS
  The one-line install: gets Git when it is missing, downloads UniNotifier with it (so it can
  update itself later) and starts the installer, which gets Python when that is missing.

    irm https://github.com/Humam-Taibeh/UniNotifier/raw/main/scripts/get.ps1 | iex

.DESCRIPTION
  Takes the latest release (a tag vX.Y.Z), not work that is not released yet.

  Runs in your own PowerShell window, so it never uses "exit" (that would close the window).
  Safe to run again: a copy already there is updated and installed again, and nothing you
  filled in is replaced. Everything is inside one function, so a half-downloaded script runs nothing.

  UNINOTIFIER_DIR   another folder (default: UniNotifier in your user folder)
  UNINOTIFIER_REPO  another copy to download from
#>
function Install-UniNotifier {
    $ErrorActionPreference = 'Continue'       # git writes its progress to stderr; exit codes are checked
    $repo = 'https://github.com/Humam-Taibeh/UniNotifier.git'
    if ($env:UNINOTIFIER_REPO) { $repo = $env:UNINOTIFIER_REPO }
    $dir = Join-Path $HOME 'UniNotifier'
    if ($env:UNINOTIFIER_DIR) { $dir = $env:UNINOTIFIER_DIR }

    function Stop-Here([string]$message, [string]$fix) {
        Write-Host ''
        Write-Host "[FAIL] $message" -ForegroundColor Red
        Write-Host "       -> $fix" -ForegroundColor Yellow
    }

    # the tags a repository publishes now; $null when it cannot be asked
    function Get-Published([string]$from, [string]$in = '.') {
        $refs = @(& git -C $in ls-remote --tags --refs $from)
        if ($LASTEXITCODE -ne 0) { return $null }
        return ,@($refs | ForEach-Object { ($_ -split 'refs/tags/')[1] })
    }
    # the newest of those releases (vX.Y.Z) on $branch of the copy, or nothing
    function Get-LatestRelease([string]$branch, $published) {
        & git -C $dir tag --merged $branch --list 'v*' --sort=-v:refname |
            Where-Object { $_ -match '^v\d+\.\d+\.\d+$' -and $published -contains $_ } | Select-Object -First 1
    }

    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        $byHand = 'install it from https://git-scm.com/download/win, open a new PowerShell and paste the line again'
        if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { Stop-Here 'Git is not installed' $byHand; return }
        Write-Host 'Installing Git (if Windows asks to allow it, press Yes) ...'
        & winget install -e --id Git.Git --accept-package-agreements --accept-source-agreements
        # this window still has the PATH from before the install
        $env:Path = @($env:Path, [Environment]::GetEnvironmentVariable('Path', 'Machine'),
                      [Environment]::GetEnvironmentVariable('Path', 'User')) -join ';'
        if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Stop-Here 'Git could not be installed' $byHand; return }
    }

    if (Test-Path (Join-Path $dir '.git')) {
        Write-Host "UniNotifier is already in $dir - updating it"
        & git -C $dir fetch --quiet --tags --force origin    # --force: a tag moved on GitHub
        $updated = $LASTEXITCODE -eq 0
        if ($updated) {
            $published = Get-Published 'origin' $dir
            $updated = $null -ne $published
        }
        if ($updated) {
            $release = Get-LatestRelease '@{u}' $published
            if (-not $release) { $release = '@{u}' }          # a repository without releases
            & git -C $dir merge --quiet --ff-only $release    # a copy already ahead stays where it is
            $updated = $LASTEXITCODE -eq 0
        }
        if (-not $updated) { Write-Host '[WARN] It could not be updated; installing the copy you have.' -ForegroundColor Yellow }
    } elseif ((Test-Path $dir) -and (Get-ChildItem $dir -Force | Select-Object -First 1)) {
        Stop-Here "$dir already exists and was not downloaded with git" 'rename that folder, then paste the line again'
        return
    } else {
        $retry = 'check your internet connection and paste the line again'
        $published = Get-Published $repo                     # asked first: nothing is left half-chosen
        if ($null -eq $published) { Stop-Here 'The download failed' $retry; return }
        & git clone $repo $dir
        if ($LASTEXITCODE -ne 0) { Stop-Here 'The download failed' $retry; return }
        $release = Get-LatestRelease 'HEAD' $published
        if ($release) { & git -C $dir reset --quiet --keep $release }
    }

    $installer = Join-Path $dir 'scripts\install.ps1'
    if (-not (Test-Path $installer)) {          # a download that was stopped half-way
        Stop-Here "$dir is not a complete copy" 'rename or delete that folder, then paste the line again'
        return
    }
    & powershell -NoProfile -ExecutionPolicy Bypass -File $installer @args
}

Install-UniNotifier @args
