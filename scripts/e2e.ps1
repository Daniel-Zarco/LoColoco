param(
  [ValidateSet('up', 'down', 'destroy', 'reset-db', 'test', 'logs')]
  [string]$Action = 'test'
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$compose = @('-p', 'locoloco-e2e', '-f', 'docker-compose.e2e.yml')
$dbUser = if ($env:E2E_POSTGRES_USER) { $env:E2E_POSTGRES_USER } else { 'locoloco_e2e' }
$dbName = if ($env:E2E_POSTGRES_DB) { $env:E2E_POSTGRES_DB } else { 'locoloco_e2e_test' }
$webPort = if ($env:E2E_WEB_PORT) { $env:E2E_WEB_PORT } else { '8090' }

function Assert-LastExit {
  param([string]$Message)
  if ($LASTEXITCODE -ne 0) {
    throw $Message
  }
}

function Start-E2eStack {
  & docker compose @compose up -d --build --wait
  Assert-LastExit 'No se pudo arrancar el stack E2E.'
}

function Reset-E2eDatabase {
  & docker compose @compose stop api worker
  Assert-LastExit 'No se pudieron detener api/worker para limpiar la base E2E.'
  Get-Content scripts/e2e-db-reset.sql -Raw |
    & docker compose @compose exec -T db psql -U $dbUser -d $dbName -v ON_ERROR_STOP=1 -f -
  Assert-LastExit 'No se pudo limpiar la base E2E.'
  & docker compose @compose up -d --wait api
  Assert-LastExit 'No se pudo reiniciar la API E2E.'
  & docker compose @compose start worker
  Assert-LastExit 'No se pudo reiniciar el worker E2E.'
}

switch ($Action) {
  'up' {
    Start-E2eStack
    Write-Host "Stack E2E listo en http://127.0.0.1:$webPort"
  }
  'down' {
    & docker compose @compose down
    Assert-LastExit 'No se pudo detener el stack E2E.'
  }
  'destroy' {
    & docker compose @compose down -v
    Assert-LastExit 'No se pudo destruir el stack y el volumen E2E.'
  }
  'reset-db' {
    Reset-E2eDatabase
    Write-Host 'Base E2E limpia.'
  }
  'logs' {
    & docker compose @compose logs -f --tail=100
  }
  'test' {
    Start-E2eStack
    Reset-E2eDatabase
    $env:E2E_BASE_URL = "http://127.0.0.1:$webPort"
    & node scripts/e2e-preflight.mjs
    Assert-LastExit 'Preflight E2E fallido.'
    & npx playwright test
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
      throw "Playwright terminó con código $exitCode."
    }
  }
}
