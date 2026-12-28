# Installs the JARVIS Device Agent on this Windows PC.
# Called by JARVIS-Setup.exe with the server URL and login typed in the wizard.
# The password is used once to log in and is never saved on the PC.

param([Parameter(Mandatory = $true)][string]$ConfigFile)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$folder = Join-Path $env:LOCALAPPDATA 'JarvisAgent'
New-Item -ItemType Directory -Force -Path $folder | Out-Null
$log = Join-Path $folder 'install.log'
try { Start-Transcript -Path $log -Force | Out-Null } catch {}

function Finish($message, $code) {
    Write-Host ''
    Write-Host $message
    try { Stop-Transcript | Out-Null } catch {}
    exit $code
}

try {
    $json = Get-Content -Path $ConfigFile -Raw -Encoding UTF8 | ConvertFrom-Json
    Remove-Item -Path $ConfigFile -Force -ErrorAction SilentlyContinue

    $server = ([string]$json.server).Trim().TrimEnd('/')
    $username = ([string]$json.username).Trim()
    $password = [string]$json.password

    if (-not $server) { $server = 'https://jarvis-oc13.onrender.com' }
    if ($server -notmatch '^https?://') { $server = 'https://' + $server }

    Write-Host "Connecting to $server ..."
    try {
        Invoke-WebRequest -Uri ($server + '/health') -UseBasicParsing -TimeoutSec 60 | Out-Null
    } catch {
        Finish "Could not reach $server. Check the server URL and the internet connection, then run the installer again." 3
    }

    Write-Host 'Logging in ...'
    $body = @{ username = $username; password = $password } | ConvertTo-Json
    try {
        Invoke-WebRequest -Uri ($server + '/auth/login') -Method Post -ContentType 'application/json' -Body $body -SessionVariable session -UseBasicParsing -TimeoutSec 30 | Out-Null
    } catch {
        Finish 'Login failed. Check the username and password, then run the installer again.' 2
    }

    Write-Host 'Downloading the setup script ...'
    try {
        $setup = Invoke-WebRequest -Uri ($server + '/device/setup.ps1') -WebSession $session -UseBasicParsing -TimeoutSec 60
    } catch {
        Finish 'Could not download the setup script from the server. Run the installer again.' 4
    }

    $script = Join-Path $folder 'setup.ps1'
    Set-Content -Path $script -Value $setup.Content -Encoding UTF8

    Write-Host 'Installing Python and the JARVIS PC support files ...'
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $script
    if ($LASTEXITCODE -ne 0) {
        Finish 'The device agent did not install. Check the internet connection and run the installer again.' 4
    }

    Write-Host 'Checking the connection ...'
    $online = $false
    for ($i = 0; $i -lt 20; $i++) {
        Start-Sleep -Seconds 2
        try {
            $status = Invoke-WebRequest -Uri ($server + '/device/status') -WebSession $session -UseBasicParsing -TimeoutSec 15
            if ($status.Content -match '"online"\s*:\s*true') { $online = $true; break }
        } catch {}
    }

    if ($online) {
        Finish 'Done. JARVIS Device Agent is connected.' 0
    }
    Finish 'Installed. The agent may take a few more seconds to connect. Check Settings -> Connect your PC.' 0
} catch {
    Finish ('Setup failed: ' + $_.Exception.Message) 4
}
