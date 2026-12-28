# Stops the JARVIS Device Agent and removes its Windows startup entry.
# Runs from the uninstaller before the files are removed.

$ErrorActionPreference = 'SilentlyContinue'

try {
    Get-CimInstance Win32_Process |
        Where-Object { $_.CommandLine -match 'device_agent\.py' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
} catch {}

Remove-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name 'JarvisDeviceAgent' -ErrorAction SilentlyContinue
