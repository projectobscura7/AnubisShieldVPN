param(
    [string]$DeviceId = "",
    [int]$DurationMinutes = 30,
    [string]$PackageName = "com.example.anubis_shield_mobile"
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

function Get-BatteryLevel {
    param(
        [Parameter(Mandatory = $true)][string]$Adb,
        [Parameter(Mandatory = $true)][string]$TargetDeviceId
    )

    $output = & $Adb -s $TargetDeviceId shell dumpsys battery
    foreach ($line in $output) {
        if ($line -match "level:\s*(\d+)") {
            return [int]$Matches[1]
        }
    }

    throw "Unable to read battery level from device output."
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
$startLevel = Get-BatteryLevel -Adb $adbExe -TargetDeviceId $DeviceId
$startTime = Get-Date

Write-Host "Battery baseline started"
Write-Host "- Device: $DeviceId"
Write-Host "- Package: $PackageName"
Write-Host "- Start level: $startLevel%"
Write-Host "- Duration: $DurationMinutes minute(s)"

& $adbExe -s $DeviceId shell monkey -p $PackageName -c android.intent.category.LAUNCHER 1 | Out-Null

Start-Sleep -Seconds $durationSeconds

$endLevel = Get-BatteryLevel -Adb $adbExe -TargetDeviceId $DeviceId
$endTime = Get-Date
$delta = $startLevel - $endLevel

Write-Host "Battery baseline summary"
Write-Host "- Start time: $startTime"
Write-Host "- End time: $endTime"
Write-Host "- Start level: $startLevel%"
Write-Host "- End level: $endLevel%"
Write-Host "- Delta: $delta%"

if ($delta -lt 0) {
    Write-Host "Battery increased during run (device likely charging)." -ForegroundColor Yellow
}
