param(
    [string]$DeviceId = "",
    [int]$DurationMinutes = 30,
    [string]$PackageName = "com.example.anubis_shield_mobile",
    [int]$SessionCount = 50
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Resolve-Adb {
    $sdkRoots = @(
        $env:ANDROID_SDK_ROOT,
        $env:ANDROID_HOME,
        (Join-Path $env:LOCALAPPDATA "Android\Sdk")
    )

    foreach ($root in $sdkRoots) {
        if ([string]::IsNullOrWhiteSpace($root)) {
            continue
        }

        $adb = Join-Path $root "platform-tools\adb.exe"
        if (Test-Path $adb) {
            return $adb
        }
    }

    throw "adb not found. Install Android platform-tools and set ANDROID_SDK_ROOT or ANDROID_HOME."
}

function Get-ConnectedDevices {
    param([Parameter(Mandatory = $true)][string]$Adb)

    $lines = & $Adb devices | Select-Object -Skip 1
    $devices = @()
    foreach ($line in $lines) {
        $trimmed = $line.Trim()
        if ([string]::IsNullOrWhiteSpace($trimmed)) {
            continue
        }
        if ($trimmed -match "\tdevice$") {
            $devices += ($trimmed -split "\s+")[0]
        }
    }
    return $devices
}

$adbExe = Resolve-Adb
$devices = @(Get-ConnectedDevices -Adb $adbExe)

if ([string]::IsNullOrWhiteSpace($DeviceId)) {
    if ($devices.Count -eq 0) {
        throw "No Android device detected. Connect a device and enable USB debugging."
    }
    if ($devices.Count -gt 1) {
        throw "Multiple devices detected: $($devices -join ', '). Pass -DeviceId."
    }
    $DeviceId = $devices[0]
}

if ($devices -notcontains $DeviceId) {
    throw "Device '$DeviceId' is not available: $($devices -join ', ')"
}

$durationSeconds = [Math]::Max(1, $DurationMinutes * 60)
$tempLogPath = Join-Path $env:TEMP "anubis-logcat-$DeviceId-$(Get-Date -Format yyyyMMdd-HHmmss).txt"

Write-Host "Crash-free baseline started"
Write-Host "- Device: $DeviceId"
Write-Host "- Package: $PackageName"
Write-Host "- Duration: $DurationMinutes minute(s)"
Write-Host "- Session count input: $SessionCount"

& $adbExe -s $DeviceId logcat -c
& $adbExe -s $DeviceId shell monkey -p $PackageName -c android.intent.category.LAUNCHER 1 | Out-Null

$logcatJob = Start-Job -ScriptBlock {
    param($adb, $device, $outputPath)
    & $adb -s $device logcat > $outputPath
} -ArgumentList $adbExe, $DeviceId, $tempLogPath

Start-Sleep -Seconds $durationSeconds

Stop-Job $logcatJob | Out-Null
Receive-Job $logcatJob -ErrorAction SilentlyContinue | Out-Null
Remove-Job $logcatJob -Force | Out-Null

$fatalCount = 0
if (Test-Path $tempLogPath) {
    $fatalCount = (Select-String -Path $tempLogPath -Pattern "FATAL EXCEPTION|AndroidRuntime" -SimpleMatch | Measure-Object).Count
}

$effectiveSessions = [Math]::Max(1, $SessionCount)
$crashFree = [Math]::Round((($effectiveSessions - [Math]::Min($fatalCount, $effectiveSessions)) / [double]$effectiveSessions) * 100, 2)

Write-Host "Crash-free baseline summary"
Write-Host "- Log file: $tempLogPath"
Write-Host "- Crash indicator count: $fatalCount"
Write-Host "- Crash-free rate estimate: $crashFree%"

if ($crashFree -lt 99.0) {
    throw "Crash-free baseline below target (99.0%)."
}
