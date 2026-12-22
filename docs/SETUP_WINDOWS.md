# Windows Setup Guide

## Required Tools

Install the following before running AnubisShield VPN locally:

1. Git
2. Docker Desktop
3. Flutter SDK
4. Android Studio (SDK + emulator)
5. Python 3.12+

## Verify Installations

```powershell
git --version
docker --version
flutter --version
python --version
```

## Local Backend Startup (Docker)

```powershell
cd infra/docker
docker compose up --build
```

Services:
- API: http://localhost:8000
- Control Plane: http://localhost:8010
- Postgres: localhost:5432
- Redis: localhost:6379

## Staging Baseline Startup (Docker)

Create staging env files from templates:

```powershell
copy infra\docker\env\api.staging.env.example infra\docker\env\api.staging.env
copy infra\docker\env\control-plane.staging.env.example infra\docker\env\control-plane.staging.env
```

Set a strong Postgres password in your shell and start staging compose:

```powershell
$env:ANUBIS_POSTGRES_PASSWORD = "<strong_password>"
.\scripts\start-staging.ps1
```

Staging health checks:

```powershell
Invoke-RestMethod http://localhost:8000/health/live
Invoke-RestMethod http://localhost:8010/health/live
```

## Monitoring and Alerting Baseline (Staging)

Start staging with Prometheus, Alertmanager, and Grafana:

```powershell
.\scripts\start-staging-monitoring.ps1
```

Observability endpoints:

- Prometheus: http://localhost:9090
- Alertmanager: http://localhost:9093
- Grafana: http://localhost:3000 (admin/admin)
- API metrics: http://localhost:8000/metrics
- Control-plane metrics: http://localhost:8010/metrics

## Local Backend Startup (No Docker)

If Docker is not available, run both backend services directly with Python 3.12:

```powershell
.\scripts\start-local-no-docker.ps1
```

Stop local no-Docker services:

```powershell
.\scripts\stop-local-no-docker.ps1
```

Restart local no-Docker services and verify health:

```powershell
.\scripts\restart-local-no-docker.ps1
```

Default ports:
- API: http://127.0.0.1:8000
- Control Plane: http://127.0.0.1:8010

## API Smoke Tests

```powershell
Invoke-RestMethod http://localhost:8000/health/live
Invoke-RestMethod http://localhost:8010/health/live
```

## QA Baseline Start (Phase QA)

Run the automated QA baseline checks:

```powershell
.\scripts\qa-baseline.ps1 -StressIterations 100
```

Optional:

```powershell
.\scripts\qa-baseline.ps1 -SkipMobile -StressIterations 200
.\scripts\qa-baseline.ps1 -ApiBaseUrl http://127.0.0.1:8000 -ControlPlaneBaseUrl http://127.0.0.1:8010
```

Pass threshold in this baseline:

- API health success rate >= 95%
- Control-plane health success rate >= 95%

## Device Matrix Baseline

Android matrix (minimum):

- Android 10 device, 4 GB RAM class, LTE + Wi-Fi
- Android 12 device, 6 GB RAM class, LTE + Wi-Fi
- Android 14 device, 8 GB RAM class, 5G + Wi-Fi

Coverage scenarios:

- Fresh install and first sign-in
- Connect, disconnect, reconnect
- Session rebind and failover recovery
- App background and resume during active tunnel
- Offline-to-online transition and retry behavior

Battery baseline measurement:

- 30-minute connected session on Wi-Fi
- 30-minute connected session on cellular
- Record battery delta and foreground/background behavior

Run battery baseline script:

```powershell
.\scripts\qa-battery-baseline.ps1 -DurationMinutes 30
```

Crash-free baseline target:

- >= 99.0% crash-free sessions in closed-beta cohort

Run crash-free baseline script:

```powershell
.\scripts\qa-crashfree-baseline.ps1 -DurationMinutes 30 -SessionCount 50
```

Latest smoke baseline (2026-05-13):

- Connectivity stress: 200 iterations, API 100%, control-plane 100%
- Battery smoke: 1 minute, delta 0%
- Crash-free smoke: 1 minute, session count input 10, crash indicators 0, estimate 100%

## Bootstrap Flutter App

```powershell
cd apps/mobile
flutter create . --platforms=android,ios
flutter pub get
flutter run
```

## Fast USB Deploy Loop (Android)

After first setup, use the helper script to build, install, and launch quickly:

```powershell
cd scripts
.\deploy-mobile.ps1 -ApiBaseUrl http://127.0.0.1:8000
```

Optional:

```powershell
.\deploy-mobile.ps1 -DeviceId <adb_device_id> -ApiBaseUrl http://127.0.0.1:8000
.\deploy-mobile.ps1 -SkipBuild
```

Note: When API base URL uses localhost/127.0.0.1, the deploy script configures `adb reverse` automatically.

## Flutter Hot-Reload Loop (Backend + Mobile)

Use this script for day-to-day local development with `flutter run` and hot reload:

```powershell
.\scripts\run-mobile-local.ps1
```

Useful flags:

```powershell
.\scripts\run-mobile-local.ps1 -DeviceId <adb_device_id>
.\scripts\run-mobile-local.ps1 -SkipBackendStart
.\scripts\run-mobile-local.ps1 -ApiBaseUrl http://10.0.2.2:8000
```

`10.0.2.2` is useful for Android emulator direct-host networking.

## One-Command Local Dev Loop (Backend + Mobile)

Start local backend services (if not already healthy) and deploy mobile over USB in one command:

```powershell
.\scripts\dev-mobile-loop.ps1
```

Useful flags:

```powershell
.\scripts\dev-mobile-loop.ps1 -DeviceId <adb_device_id>
.\scripts\dev-mobile-loop.ps1 -SkipBuild
.\scripts\dev-mobile-loop.ps1 -SkipBackendStart
```

## Next Integration Task

Validate end-to-end mobile connect and rebind flow against local API (`/v1/devices/register`, `/v1/sessions`, `/v1/sessions/{id}/rebind`) and capture logs for QA baseline.
