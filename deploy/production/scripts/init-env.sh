#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
if [[ -e .env ]]; then
  echo "Production .env already exists, skipping initialization."
  exit 0
fi

umask 077
db_password=$(openssl rand -hex 32)
jwt_secret=$(openssl rand -hex 32)
set -C
sed -e "s/^POSTGRES_PASSWORD=$/POSTGRES_PASSWORD=$db_password/" \
    -e "s/^JWT_SECRET_KEY=$/JWT_SECRET_KEY=$jwt_secret/" \
    .env.example > .env

echo "Created production .env. Set APP_DOMAIN, ACME_EMAIL and BACKEND_CORS_ORIGINS."
