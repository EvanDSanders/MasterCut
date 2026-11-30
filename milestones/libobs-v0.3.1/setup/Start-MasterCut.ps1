$ErrorActionPreference = 'Stop'
$Mutex = New-Object System.Threading.Mutex($false, 'Local\MasterCutNativeLauncher')
if (-not $Mutex.WaitOne(0)) {
    Write-Host 'MasterCut is already open or setup is running.'
    exit 1
}
$Project = Split-Path $PSScriptRoot -Parent
$Runtime = Join-Path $env:LOCALAPPDATA 'MasterCutNative'
New-Item -ItemType Directory -Force -Path $Runtime | Out-Null
$Log = Join-Path $Runtime 'setup.log'
Start-Transcript -Path $Log -Append | Out-Null
try {
    if (-not [Environment]::Is64BitOperatingSystem -or $env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { throw 'This package currently targets x64 Windows 10/11.' }
    Write-Host 'MasterCut - first-run setup and launcher' -ForegroundColor Cyan
    Write-Host 'Missing Python, FFmpeg and Microsoft runtime dependencies will be installed using WinGet.'
    Write-Host 'OBS libraries are downloaded privately. OBS Studio is not installed or started. Windows may request dependency installer permission.'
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
                & $Candidate -c 'import sys, struct, venv; sys.exit(0 if (3,11) <= sys.version_info[:2] <= (3,13) and struct.calcsize(chr(80)) == 8 else 1)' 2>$null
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
    if (-not (Test-Path (Join-Path $env:WINDIR 'System32\vcruntime140_1.dll'))) {
        Install-PackageId 'Microsoft.VCRedist.2015+.x64'
    }
    $Native = Join-Path $Runtime 'obs-32.0.2'
    $NativeMarker = Join-Path $Native 'runtime.complete'
    if (-not (Test-Path $NativeMarker)) {
        $Archive = Join-Path $Runtime 'OBS-32.0.2-Windows-x64.zip'
        $Expected = '60b4510590140bd83625cc694d4ccd56b34fb499fc41d18c9558636a53ceabfa'
        if (-not (Test-Path $Archive) -or (Get-FileHash -Algorithm SHA256 $Archive).Hash.ToLower() -ne $Expected) {
            Write-Host 'Downloading the pinned OBS library runtime (OBS Studio will not be launched)...'
            $ProgressPreference = 'SilentlyContinue'
            Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/obsproject/obs-studio/releases/download/32.0.2/OBS-Studio-32.0.2-Windows-x64.zip' -OutFile $Archive
        }
        if ((Get-FileHash -Algorithm SHA256 $Archive).Hash.ToLower() -ne $Expected) {
            throw 'Runtime checksum did not match. Setup stopped; no unverified archive will be extracted.'
        }
        Expand-Archive -LiteralPath $Archive -DestinationPath $Native -Force
        if (-not (Test-Path (Join-Path $Native 'bin\64bit\obs.dll'))) { throw 'The expected libobs DLL was not found.' }
        Set-Content $NativeMarker '32.0.2'
    }
    $Venv = Join-Path $Runtime 'venv'
    $VenvPython = Join-Path $Venv 'Scripts\python.exe'
    if (-not (Test-Path $VenvPython)) {
        & $Python -m venv $Venv
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the private Python environment.' }
    }
    $Stamp = Join-Path $Runtime 'package-version.txt'
    $Version = '0.3.1'
    if (-not (Test-Path $Stamp) -or (Get-Content $Stamp -Raw).Trim() -ne $Version) {
        & $VenvPython -m pip install --disable-pip-version-check "$Project"
        if ($LASTEXITCODE -ne 0) { throw 'Python package installation failed; check internet access and retry.' }
        Set-Content $Stamp $Version
    }
    Stop-Transcript | Out-Null
    & $VenvPython -m mastercut.bootstrap --base $Runtime --runtime $Native --ffmpeg $FFmpeg --ffprobe $FFprobe
    if ($LASTEXITCODE -ne 0) { throw 'MasterCut configuration setup failed.' }
    & $VenvPython -m mastercut.gui --config (Join-Path $Runtime 'mastercut.json')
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
