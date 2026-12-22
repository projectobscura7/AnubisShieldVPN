Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

Push-Location "$PSScriptRoot\..\infra\docker"
try {
    docker compose up --build
}
finally {
    Pop-Location
}
