<#
.SYNOPSIS
  Manage a project-local PostgreSQL 16 cluster for Quantara development on Windows
  without Docker (roadmap P0 "native Postgres" fallback).

.DESCRIPTION
  Binaries:  .tools/pgsql   (portable EDB binaries zip; see docs/DEVELOPMENT.md)
  Data dir:  .pgdata         (gitignored)
  Listens:   127.0.0.1:5433 only (5433 avoids clashing with a system Postgres)

  Roles/databases created by `init`:
    - superuser `postgres` with a random password saved to .tools/pg-superuser-password.txt
    - app role `quantara` (password `quantara_dev`, LOCAL DEVELOPMENT ONLY)
    - databases `quantara` and `quantara_test`, owned by `quantara`

.EXAMPLE
  ./scripts/dev-db.ps1 init     # once
  ./scripts/dev-db.ps1 start
  ./scripts/dev-db.ps1 status
  ./scripts/dev-db.ps1 stop
#>
param(
  [Parameter(Mandatory = $true, Position = 0)]
  [ValidateSet('init', 'start', 'stop', 'status', 'psql')]
  [string]$Action,
  [int]$Port = 5433
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Bin = Join-Path $Root '.tools/pgsql/bin'
$Data = Join-Path $Root '.pgdata'
$LogFile = Join-Path $Root '.tools/postgres.log'
$PwFile = Join-Path $Root '.tools/pg-superuser-password.txt'

if (-not (Test-Path (Join-Path $Bin 'pg_ctl.exe'))) {
  throw "PostgreSQL binaries not found at $Bin. See docs/DEVELOPMENT.md section 'Database without Docker'."
}

function Start-Cluster {
  # pg_ctl hands its stdout/stderr to the server process; piping it in PowerShell
  # would block forever. Let cmd redirect to NUL so only the log file is written.
  $ctl = Join-Path $Bin 'pg_ctl.exe'
  cmd /c "`"$ctl`" -D `"$Data`" -l `"$LogFile`" -w start >NUL 2>&1"
  if ($LASTEXITCODE -ne 0) { throw "pg_ctl start failed; see $LogFile" }
}

function Invoke-Psql([string]$Sql, [string]$Db = 'postgres') {
  $env:PGPASSWORD = (Get-Content $PwFile -Raw).Trim()
  try {
    & (Join-Path $Bin 'psql.exe') -h 127.0.0.1 -p $Port -U postgres -d $Db -v ON_ERROR_STOP=1 -q -c $Sql
    if ($LASTEXITCODE -ne 0) { throw "psql failed: $Sql" }
  } finally { Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue }
}

switch ($Action) {
  'init' {
    if (Test-Path (Join-Path $Data 'PG_VERSION')) { Write-Host "Cluster already initialised at $Data"; break }
    $bytes = New-Object byte[] 24
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $pw = [Convert]::ToBase64String($bytes) -replace '[+/=]', 'x'
    Set-Content -Path $PwFile -Value $pw -NoNewline -Encoding ascii
    $tmp = New-TemporaryFile
    Set-Content -Path $tmp -Value $pw -NoNewline -Encoding ascii
    & (Join-Path $Bin 'initdb.exe') -D $Data -U postgres --pwfile=$tmp --auth=scram-sha-256 -E UTF8 --locale=C | Out-Null
    Remove-Item $tmp
    if ($LASTEXITCODE -ne 0) { throw 'initdb failed' }
    Add-Content -Path (Join-Path $Data 'postgresql.conf') -Value "`nlisten_addresses = '127.0.0.1'`nport = $Port`ntimezone = 'UTC'`n"
    Start-Cluster
    Invoke-Psql "CREATE ROLE quantara LOGIN PASSWORD 'quantara_dev';"
    Invoke-Psql 'CREATE DATABASE quantara OWNER quantara;'
    Invoke-Psql 'CREATE DATABASE quantara_test OWNER quantara;'
    Write-Host "Initialised and started PostgreSQL on 127.0.0.1:$Port (data: $Data)"
  }
  'start' {
    Start-Cluster
    Write-Host "PostgreSQL running on 127.0.0.1:$Port"
  }
  'stop' {
    & (Join-Path $Bin 'pg_ctl.exe') -D $Data -w stop
  }
  'status' {
    & (Join-Path $Bin 'pg_ctl.exe') -D $Data status
  }
  'psql' {
    $env:PGPASSWORD = 'quantara_dev'
    & (Join-Path $Bin 'psql.exe') -h 127.0.0.1 -p $Port -U quantara -d quantara
  }
}
