param(
    [string]$DeviceId = "",
    [string]$ApiBaseUrl = "http://127.0.0.1:8000",
    [string]$ApiCertSha256Pins = "",
    [switch]$EnableAdbReverse,
    [switch]$SkipBuild
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path "$PSScriptRoot\.."
$mobileDir = Join-Path $repoRoot "apps/mobile"
$apkPath = Join-Path $mobileDir "build/app/outputs/flutter-apk/app-debug.apk"
$tempApkPath = "/data/local/tmp/anubis-debug.apk"

if (-not $PSBoundParameters.ContainsKey("EnableAdbReverse")) {
    $EnableAdbReverse = $true
}

function Resolve-FlutterBinary {
    $flutterCommand = Get-Command flutter -ErrorAction SilentlyContinue
    if ($null -ne $flutterCommand -and -not [string]::IsNullOrWhiteSpace($flutterCommand.Source)) {
        return $flutterCommand.Source
    }

    $candidates = @(
        "C:\src\flutter\bin\flutter.bat",
        (Join-Path $env:USERPROFILE "flutter\bin\flutter.bat"),
        (Join-Path $env:USERPROFILE "development\flutter\bin\flutter.bat"),
        (Join-Path $env:LOCALAPPDATA "flutter\bin\flutter.bat")
    )

    foreach ($candidate in $candidates) {
        if (Test-Path $candidate) {
            return $candidate
        }
    }

    throw "Flutter executable not found. Add flutter to PATH or install Flutter in a common location."
}

function Resolve-PlatformTools {
    $sdkRoots = @(
        $env:ANDROID_SDK_ROOT,
        $env:ANDROID_HOME,
        (Join-Path $env:LOCALAPPDATA "Android\Sdk")
    )

    foreach ($root in $sdkRoots) {
        if ([string]::IsNullOrWhiteSpace($root)) {
            continue
        }

        $toolsPath = Join-Path $root "platform-tools"
        $adbPath = Join-Path $toolsPath "adb.exe"
        if (Test-Path $adbPath) {
            return $toolsPath
        }
    }

    throw "adb not found. Install Android platform-tools and set ANDROID_SDK_ROOT or ANDROID_HOME."
}

function Resolve-JavaHome {
    $candidates = @(
        $env:JAVA_HOME,
        "C:\Program Files\Microsoft\jdk-21.0.11.10-hotspot",
        "C:\Program Files\Android\Android Studio\jbr"
    )

    foreach ($candidate in $candidates) {
        if ([string]::IsNullOrWhiteSpace($candidate)) {
            continue
        }
        if (Test-Path (Join-Path $candidate "bin\java.exe")) {
            return $candidate
        }
    }

    throw "Java runtime not found. Install a JDK and set JAVA_HOME."
}

$flutterBin = Resolve-FlutterBinary
$platformTools = Resolve-PlatformTools
$javaHome = Resolve-JavaHome
$adbExe = Join-Path $platformTools "adb.exe"

if (-not (Test-Path $flutterBin)) {
    throw "Flutter not found at $flutterBin"
}
if (-not (Test-Path $adbExe)) {
    throw "adb not found at $platformTools"
}
if (-not (Test-Path (Join-Path $javaHome "bin\java.exe"))) {
    throw "Java not found at $javaHome"
}

$env:JAVA_HOME = $javaHome
$env:ANDROID_SDK_ROOT = Join-Path $env:LOCALAPPDATA "Android\Sdk"
$env:ANDROID_HOME = $env:ANDROID_SDK_ROOT
$env:Path = "C:\src\flutter\bin;$platformTools;$javaHome\bin;" + $env:Path

function Get-ConnectedAndroidDevice {
    $lines = & $adbExe devices | Select-Object -Skip 1
    $connected = @()
    foreach ($line in $lines) {
        $trimmed = $line.Trim()
        if ([string]::IsNullOrWhiteSpace($trimmed)) {
            continue
        }
        if ($trimmed -match "\tdevice$") {
            $connected += ($trimmed -split "\s+")[0]
        }
    }
    return $connected
}

$devices = @(Get-ConnectedAndroidDevice)
if ($DeviceId -eq "") {
    if ($devices.Count -eq 0) {
        throw "No Android device detected by adb. Connect phone and enable USB debugging."
    }
    if ($devices.Count -gt 1) {
        throw "Multiple devices connected: $($devices -join ', '). Pass -DeviceId explicitly."
    }
    $DeviceId = $devices[0]
}

if ($devices -notcontains $DeviceId) {
    throw "Device '$DeviceId' is not in connected adb devices: $($devices -join ', ')"
}

Write-Host "Using device: $DeviceId"
Write-Host "API base URL: $ApiBaseUrl"
if (-not [string]::IsNullOrWhiteSpace($ApiCertSha256Pins)) {
    Write-Host "API certificate pins configured"
}

Push-Location $mobileDir
try {
    if (-not $SkipBuild) {
        $buildArgs = @(
            "build",
            "apk",
            "--debug",
            "--dart-define=API_BASE_URL=$ApiBaseUrl"
        )
        if (-not [string]::IsNullOrWhiteSpace($ApiCertSha256Pins)) {
            $buildArgs += "--dart-define=API_CERT_SHA256_PINS=$ApiCertSha256Pins"
        }

        & $flutterBin @buildArgs
    }

    if (-not (Test-Path $apkPath)) {
        throw "APK not found at $apkPath"
    }

    if ($EnableAdbReverse) {
        $uri = [Uri]$ApiBaseUrl
        $isLocalHost = $uri.Host -in @("127.0.0.1", "localhost")
        if ($isLocalHost) {
            $apiPort = if ($uri.IsDefaultPort) { 80 } else { $uri.Port }
            if ($uri.Scheme -eq "https" -and $uri.IsDefaultPort) {
                $apiPort = 443
            }

            Write-Host "Configuring adb reverse: tcp:$apiPort -> tcp:$apiPort"
            & $adbExe -s $DeviceId reverse "tcp:$apiPort" "tcp:$apiPort"
        }
    }

    & $adbExe -s $DeviceId push $apkPath $tempApkPath
    & $adbExe -s $DeviceId shell pm install -r -t $tempApkPath
    & $adbExe -s $DeviceId shell monkey -p com.example.anubis_shield_mobile -c android.intent.category.LAUNCHER 1

    Write-Host "Deploy complete. App launched on device $DeviceId."
}
finally {
    Pop-Location
}
