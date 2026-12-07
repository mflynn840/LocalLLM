$ErrorActionPreference = 'Stop'

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [Security.Principal.WindowsPrincipal]::new($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    $arguments = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"")
    Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList $arguments -Wait
    exit 0
}

$taskDirectory = Join-Path $env:LOCALAPPDATA 'LocalLLM'
New-Item -ItemType Directory -Path $taskDirectory -Force | Out-Null
$backendScript = Join-Path $taskDirectory 'backend-lan.ps1'
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'backend-lan.ps1') -Destination $backendScript -Force

$Distro = ''
$LinuxScriptDirectory = ''
if ($PSScriptRoot -match '^\\\\wsl(?:\.localhost|\$)\\([^\\]+)\\(.+)$') {
    $Distro = $Matches[1]
    $LinuxScriptDirectory = '/' + ($Matches[2] -replace '\\', '/')
} else {
    $distroOutput = (& wsl.exe --exec bash -lc 'printf "%s" "$WSL_DISTRO_NAME"' 2>&1 | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $distroOutput) {
        throw "Could not discover the default WSL distribution: $distroOutput"
    }
    $Distro = $distroOutput
    $pathOutput = (& wsl.exe --distribution $Distro --exec wslpath -a -- $PSScriptRoot 2>&1 | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $pathOutput) {
        throw "Could not map this checkout into WSL: $pathOutput"
    }
    $LinuxScriptDirectory = $pathOutput
}
if ($Distro -notmatch '^[A-Za-z0-9._ -]+$') { throw "Invalid discovered WSL distribution: $Distro" }
$LinuxScriptDirectory = $LinuxScriptDirectory.TrimEnd('/')
if ($LinuxScriptDirectory -notmatch "^/[A-Za-z0-9._ /-]+/scripts/backend$") {
    throw "The installer must run from a LocalLLM scripts/backend checkout; found '$LinuxScriptDirectory'."
}
$LinuxProjectPath = $LinuxScriptDirectory -replace '/scripts/backend$', ''
$repoCheck = & wsl.exe --distribution $Distro --exec test -f "$LinuxProjectPath/start.sh"
if ($LASTEXITCODE -ne 0) { throw "The LocalLLM checkout was not found at '$LinuxProjectPath' in WSL '$Distro'." }

$trigger = New-ScheduledTaskTrigger -AtLogOn -User $identity.Name
$userPrincipal = New-ScheduledTaskPrincipal -UserId $identity.User.Value -LogonType Interactive -RunLevel Limited
$adminPrincipal = New-ScheduledTaskPrincipal -UserId $identity.User.Value -LogonType Interactive -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 2)
$linuxStartup = "cd '$LinuxProjectPath' && ./scripts/backend/start-backend-boot.sh"
$startupAction = New-ScheduledTaskAction -Execute 'wsl.exe' `
    -Argument "--distribution `"$Distro`" --exec bash -lc `"$linuxStartup`""
Register-ScheduledTask -TaskName 'Local AI Backend Startup' `
    -Action $startupAction `
    -Trigger $trigger -Principal $userPrincipal -Settings $settings `
    -Description 'Starts LocalLLM backend mode in the current WSL user session at Windows logon.' -Force | Out-Null
Register-ScheduledTask -TaskName 'Local AI Backend' `
    -Action (New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$backendScript`" -Distro `"$Distro`" -LinuxProjectPath `"$LinuxProjectPath`"") `
    -Trigger $trigger -Principal $adminPrincipal -Settings $settings `
    -Description 'Refreshes Windows-to-WSL LocalSubnet forwarding for LocalLLM at Windows logon.' -Force | Out-Null

Write-Output "Installed normal-user startup and elevated LAN forwarding tasks for '$LinuxProjectPath' in WSL '$Distro'."
