#!/bin/sh
set -eu
cd "$(dirname "$0")/.."

if [ ! -e .env.docker ]; then
    password=$(openssl rand -hex 32)
    jwt=$(openssl rand -hex 32)
    (
        umask 077
        set -C
        sed -e "s/^POSTGRES_PASSWORD=$/POSTGRES_PASSWORD=$password/" \
            -e "s/^JWT_SECRET_KEY=$/JWT_SECRET_KEY=$jwt/" \
            .env.docker.example > .env.docker
    )
    echo 'Created .env.docker. Keep it private and back it up.'
fi
if [ "${1:-}" = "--init-only" ]; then exit 0; fi
docker compose --env-file .env.docker up -d --build --wait --wait-timeout 240 || {
    echo 'Startup failed. See DOCKER.md for logs and upgrade instructions.' >&2
    exit 1
}
address=$(docker compose --env-file .env.docker port frontend 80)
echo "Ouki is ready at http://$address"
