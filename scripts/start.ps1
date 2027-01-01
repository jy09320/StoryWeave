param([switch]$InitOnly)
$ErrorActionPreference = 'Stop'

function New-OukiSecret {
    $bytes = New-Object byte[] 32
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    return [BitConverter]::ToString($bytes).Replace('-', '').ToLowerInvariant()
}

Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    $path = Join-Path (Get-Location) '.env.docker'
    if (-not (Test-Path -LiteralPath $path)) {
        $config = Get-Content -Raw -LiteralPath '.env.docker.example'
        foreach ($key in 'POSTGRES_PASSWORD', 'JWT_SECRET_KEY') {
            $config = $config -replace "(?m)^$key=(?=\r?$)", ($key + '=' + (New-OukiSecret))
        }
        $stream = [IO.File]::Open($path, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
        try {
            $bytes = [Text.Encoding]::UTF8.GetBytes($config)
            $stream.Write($bytes, 0, $bytes.Length)
        } finally { $stream.Dispose() }
        Write-Output 'Created .env.docker. Keep it private and back it up.'
    }
    if ($InitOnly) { return }
    docker compose --env-file .env.docker up -d --build --wait --wait-timeout 240
    if ($LASTEXITCODE -ne 0) { throw 'Startup failed. See DOCKER.md for logs and upgrade instructions.' }
    $address = docker compose --env-file .env.docker port frontend 80
    if ($LASTEXITCODE -ne 0) { throw 'Cannot determine frontend port.' }
    Write-Output "Ouki is ready at http://$address"
} finally { Pop-Location }
