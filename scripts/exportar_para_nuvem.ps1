# Exporta o banco local do Cadastro para um arquivo .sql (migração → Supabase)
# Uso: .\scripts\exportar_para_nuvem.ps1 -OutFile .\cadastro_dump.sql

param(
    [string]$OutFile = "cadastro_dump.sql",
    [string]$DatabaseUrl = $env:DATABASE_URL
)

$ErrorActionPreference = "Stop"
if (-not $DatabaseUrl) {
    $envPath = Join-Path (Split-Path $PSScriptRoot -Parent) ".env"
    if (Test-Path $envPath) {
        Get-Content $envPath | ForEach-Object {
            if ($_ -match '^\s*DATABASE_URL=(.+)$') { $DatabaseUrl = $Matches[1].Trim() }
        }
    }
}
if (-not $DatabaseUrl) {
    Write-Error "Defina DATABASE_URL ou passe -DatabaseUrl"
}

# postgresql+psycopg://user:pass@host:port/db → URL para pg_dump
$url = $DatabaseUrl -replace '^postgresql\+psycopg://', 'postgresql://' -replace '^postgres://', 'postgresql://'

$pgDump = Get-Command pg_dump -ErrorAction SilentlyContinue
if (-not $pgDump) {
    $candidates = @(
        "C:\Program Files\PostgreSQL\17\bin\pg_dump.exe",
        "C:\Program Files\PostgreSQL\16\bin\pg_dump.exe"
    )
    foreach ($c in $candidates) {
        if (Test-Path $c) { $pgDump = $c; break }
    }
}
if (-not $pgDump) {
    Write-Error "pg_dump não encontrado. Instale PostgreSQL client tools."
}

Write-Host "Exportando para $OutFile ..."
& $pgDump $url --no-owner --no-acl -f $OutFile
Write-Host "OK. Importe no Supabase com:"
Write-Host "  psql `"DATABASE_URL_SUPABASE`" -f $OutFile"
Write-Host "Ou use o SQL Editor / Database → Import no painel do Supabase."
