# Generate AnubisShield VPN release keystore
# Run this ONCE. Keep the output files and passwords safe — you need them for every future release.
#
# Usage:
#   .\scripts\generate-keystore.ps1
#
# Output:
#   apps\mobile\android\keystore\release.keystore

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$keystoreDir = Join-Path $PSScriptRoot "..\apps\mobile\android\keystore"
$keystorePath = Join-Path $keystoreDir "release.keystore"

if (Test-Path $keystorePath) {
    Write-Host "Keystore already exists at $keystorePath" -ForegroundColor Yellow
    Write-Host "Delete it manually if you want to regenerate." -ForegroundColor Yellow
    exit 0
}

New-Item -ItemType Directory -Path $keystoreDir -Force | Out-Null

Write-Host "Generating release keystore for AnubisShield VPN..." -ForegroundColor Cyan
Write-Host "You will be prompted for passwords. Record them somewhere safe." -ForegroundColor Yellow
Write-Host ""

# Check keytool is available
if (-not (Get-Command keytool -ErrorAction SilentlyContinue)) {
    Write-Error "keytool not found. Install JDK and add it to PATH. Android Studio includes it at: C:\Program Files\Android\Android Studio\jbr\bin"
    exit 1
}

keytool -genkey -v `
    -keystore $keystorePath `
    -alias anubis `
    -keyalg RSA `
    -keysize 2048 `
    -validity 10000 `
    -dname "CN=AnubisShield VPN, OU=Engineering, O=AnubisShield, L=Unknown, S=Unknown, C=US"

Write-Host ""
Write-Host "Keystore generated at: $keystorePath" -ForegroundColor Green
Write-Host ""
Write-Host "Now set these environment variables before building a release:" -ForegroundColor Cyan
Write-Host '  $env:ANUBIS_KEYSTORE_FILE    = "android/keystore/release.keystore"'
Write-Host '  $env:ANUBIS_KEYSTORE_PASSWORD = "<your keystore password>"'
Write-Host '  $env:ANUBIS_KEY_ALIAS         = "anubis"'
Write-Host '  $env:ANUBIS_KEY_PASSWORD      = "<your key password>"'
Write-Host ""
Write-Host "Then build the release AAB:" -ForegroundColor Cyan
Write-Host "  cd apps\mobile"
Write-Host "  flutter build appbundle --release"
