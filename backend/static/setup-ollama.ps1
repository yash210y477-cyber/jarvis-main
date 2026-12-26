# JARVIS one-click Ollama setup for Windows.
# Run in PowerShell: irm https://jarvis-oc13.onrender.com/setup-ollama.ps1 | iex
# It installs Ollama (if missing), lets this website talk to it, restarts
# Ollama, and downloads the small llama3.2:3b model. No admin rights needed.

$ErrorActionPreference = 'Stop'
$origin = 'https://jarvis-oc13.onrender.com'
$model = 'llama3.2:3b'
$app = "$env:LOCALAPPDATA\Programs\Ollama\ollama app.exe"
$exe = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"

function Say($text) { Write-Host "[JARVIS] $text" -ForegroundColor Cyan }

Say "Step 1/4: Install Ollama (only if it is missing)"
if (-not (Test-Path $exe) -and -not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Say "Downloading and installing Ollama..."
    irm https://ollama.com/install.ps1 | iex
} else {
    Say "Ollama is already installed."
}

if (-not (Test-Path $exe)) {
    $cmd = Get-Command ollama -ErrorAction SilentlyContinue
    if ($cmd) { $exe = $cmd.Source }
}

Say "Step 2/4: Allow this website (OLLAMA_ORIGINS)"
[Environment]::SetEnvironmentVariable('OLLAMA_ORIGINS', $origin, 'User')
$env:OLLAMA_ORIGINS = $origin

Say "Step 3/4: Restart Ollama"
Get-Process -Name 'ollama app', 'ollama' -ErrorAction SilentlyContinue | ForEach-Object {
    Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
}
Start-Sleep -Seconds 2
if (Test-Path $app) {
    Start-Process -FilePath $app
} elseif (Test-Path $exe) {
    Start-Process -FilePath $exe -ArgumentList 'serve' -WindowStyle Hidden
} else {
    throw "Ollama was not found after install. Open the Ollama app once and run this setup again."
}

$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 1
    try {
        $r = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3
        if ($r.StatusCode -eq 200) { $ready = $true; break }
    } catch { }
}
if (-not $ready) {
    throw "Ollama did not answer at http://127.0.0.1:11434. Open the Ollama app and run this setup again."
}
Say "Ollama is running."

Say "Step 4/4: Download the model $model (about 2 GB, one time)"
& $exe pull $model
if ($LASTEXITCODE -ne 0) { throw "Model download failed. Run: ollama pull $model" }

Say "All done. Open $origin, go to Models -> Local (Ollama), press Check connection and pick $model."
