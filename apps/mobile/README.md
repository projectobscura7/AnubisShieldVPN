# Mobile App (Flutter)

This folder contains the AnubisShield VPN Flutter client code.

## Bootstrap

Generate missing platform folders from this directory after installing Flutter:

```powershell
cd apps/mobile
flutter create . --platforms=android,ios
```

Then install dependencies and run:

```powershell
flutter pub get
flutter run
```

For local backend integration on Windows (starts backend if needed, configures adb reverse for localhost, and runs Flutter with dart-define):

```powershell
cd ..\..
.\scripts\run-mobile-local.ps1
```

Useful options:

```powershell
.\scripts\run-mobile-local.ps1 -DeviceId <adb_device_id>
.\scripts\run-mobile-local.ps1 -SkipBackendStart
.\scripts\run-mobile-local.ps1 -ApiBaseUrl http://10.0.2.2:8000
```

For HTTPS environments, enable certificate pinning with SHA-256 certificate fingerprints (base64):

```powershell
flutter run --dart-define="API_BASE_URL=https://api.example.com" --dart-define="API_CERT_SHA256_PINS=sha256/BASE64_PIN_1,sha256/BASE64_PIN_2"
```

When API base URL is HTTP (local dev), pinning is skipped.

## MVP Screens

- Splash and onboarding
- Sign in and account setup
- Home (connect/disconnect)
- Server selection
- Diagnostics

## Platform Integration Notes

- Android: integrate WireGuard tunnel provider APIs.
- iOS: implement Network Extension flow for tunnel management.
- Store device keypairs in secure platform key storage.
