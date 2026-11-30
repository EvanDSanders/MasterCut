$ErrorActionPreference = 'Stop'
$Mutex = New-Object System.Threading.Mutex($false, 'Local\MasterCutLauncher')
if (-not $Mutex.WaitOne(0)) {
    Write-Host 'MasterCut is already open or setup is running.'
    exit 1
}
$Project = Split-Path $PSScriptRoot -Parent
$Runtime = Join-Path $env:LOCALAPPDATA 'MasterCut'
New-Item -ItemType Directory -Force -Path $Runtime | Out-Null
$Log = Join-Path $Runtime 'setup.log'
Start-Transcript -Path $Log -Append | Out-Null
try {
    if (-not [Environment]::Is64BitOperatingSystem -or $env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { throw 'This package currently targets x64 Windows 10/11.' }
    Write-Host 'MasterCut - first-run setup and launcher' -ForegroundColor Cyan
    Write-Host 'Missing Python, FFmpeg and OBS packages will be installed using WinGet.'
    Write-Host 'An isolated OBS copy will be prepared for MasterCut. Windows may request installer permission.'
    function Refresh-Path {
        $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
    }
    function Install-PackageId([string]$Id) {
        if (-not (Get-Command winget.exe -ErrorAction SilentlyContinue)) {
            throw 'WinGet is missing. Install/update Microsoft App Installer from the Microsoft Store, then launch again.'
        }
        & winget.exe install --id $Id --exact --source winget --accept-package-agreements --accept-source-agreements --silent --disable-interactivity
        if ($LASTEXITCODE -ne 0) { throw "WinGet could not install $Id (exit $LASTEXITCODE). Check setup.log." }
        Refresh-Path
    }
    function Find-Python {
        $Candidates = @(
            (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'),
            (Join-Path $env:ProgramFiles 'Python312\python.exe')
        )
        $Command = Get-Command python.exe -ErrorAction SilentlyContinue
        if ($Command -and $Command.Source -notlike '*\WindowsApps\*') { $Candidates += $Command.Source }
        foreach ($Candidate in $Candidates) {
            if (Test-Path $Candidate) {
                & $Candidate -c 'import sys, tkinter, venv; sys.exit(0 if (3,11) <= sys.version_info[:2] <= (3,13) else 1)' 2>$null
                if ($LASTEXITCODE -eq 0) { return $Candidate }
            }
        }
        return $null
    }
    function Find-FFmpeg([string]$Name) {
        $Command = Get-Command "$Name.exe" -ErrorAction SilentlyContinue
        if ($Command) { return $Command.Source }
        $Links = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links\$Name.exe"
        if (Test-Path $Links) { return $Links }
        $Packages = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages'
        if (Test-Path $Packages) {
            $Found = Get-ChildItem $Packages -Directory -Filter 'Gyan.FFmpeg_*' | Get-ChildItem -Recurse -File -Filter "$Name.exe" | Select-Object -First 1
            if ($Found) { return $Found.FullName }
        }
        return $null
    }
    function Find-OBS {
        $Candidates = @(
            (Join-Path $env:ProgramFiles 'obs-studio\bin\64bit\obs64.exe'),
            (Join-Path $env:LOCALAPPDATA 'Programs\obs-studio\bin\64bit\obs64.exe')
        )
        foreach ($Candidate in $Candidates) { if (Test-Path $Candidate) { return $Candidate } }
        return $null
    }
    $Python = Find-Python
    if (-not $Python) { Install-PackageId 'Python.Python.3.12'; $Python = Find-Python }
    if (-not $Python) { throw 'Python was installed but could not be located. Restart Windows and launch again.' }
    $FFmpeg = Find-FFmpeg 'ffmpeg'
    $FFprobe = Find-FFmpeg 'ffprobe'
    if (-not $FFmpeg -or -not $FFprobe) {
        Install-PackageId 'Gyan.FFmpeg'
        $FFmpeg = Find-FFmpeg 'ffmpeg'; $FFprobe = Find-FFmpeg 'ffprobe'
    }
    if (-not $FFmpeg -or -not $FFprobe) { throw 'Could not locate FFmpeg and FFprobe after installation.' }
    $Portable = Join-Path $Runtime 'obs'
    $ObsExe = Join-Path $Portable 'bin\64bit\obs64.exe'
    if (-not (Test-Path (Join-Path $Portable 'mastercut-copy.complete'))) {
        $InstalledObs = Find-OBS
        if (-not $InstalledObs) { Install-PackageId 'OBSProject.OBSStudio'; $InstalledObs = Find-OBS }
        if (-not $InstalledObs) { throw 'Could not locate OBS Studio in its standard installation directory.' }
        $ObsRoot = Split-Path (Split-Path (Split-Path $InstalledObs -Parent) -Parent) -Parent
        Write-Host 'Preparing a dedicated OBS copy (this can take a few minutes)...'
        New-Item -ItemType Directory -Force -Path $Portable | Out-Null
        foreach ($Folder in @('bin', 'data', 'obs-plugins')) {
            & robocopy.exe (Join-Path $ObsRoot $Folder) (Join-Path $Portable $Folder) /E /R:1 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
            if ($LASTEXITCODE -ge 8) { throw "Failed to copy OBS $Folder." }
        }
        New-Item -ItemType File -Force -Path (Join-Path $Portable 'portable_mode.txt') | Out-Null
        Set-Content (Join-Path $Portable 'mastercut-copy.complete') '1'
    }
    if (-not (Test-Path $ObsExe)) { throw 'The dedicated OBS executable is missing.' }
    $Venv = Join-Path $Runtime 'venv'
    $VenvPython = Join-Path $Venv 'Scripts\python.exe'
    if (-not (Test-Path $VenvPython)) {
        & $Python -m venv $Venv
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the private Python environment.' }
    }
    $Stamp = Join-Path $Runtime 'package-version.txt'
    $Version = '0.2.0'
    if (-not (Test-Path $Stamp) -or (Get-Content $Stamp -Raw).Trim() -ne $Version) {
        & $VenvPython -m pip install --disable-pip-version-check "$Project[hotkeys]"
        if ($LASTEXITCODE -ne 0) { throw 'Python package installation failed; check internet access and retry.' }
        Set-Content $Stamp $Version
    }
    Stop-Transcript | Out-Null
    & $VenvPython -m mastercut.desktop --runtime $Runtime --obs $ObsExe --ffmpeg $FFmpeg --ffprobe $FFprobe
    if ($LASTEXITCODE -ne 0) { throw 'MasterCut exited with an error.' }
} catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    Write-Host "Setup log: $Log"
    try { Stop-Transcript | Out-Null } catch {}
    exit 1
} finally {
    $Mutex.ReleaseMutex()
    $Mutex.Dispose()
}
