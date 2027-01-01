#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

ENV_FILE="${ROOT}/.env"
EXAMPLE="${ROOT}/.env.example"

if [[ -f "$ENV_FILE" ]]; then
  echo ".env already exists — leaving it unchanged."
  exit 0
fi

if [[ ! -f "$EXAMPLE" ]]; then
  echo "Missing ${EXAMPLE}" >&2
  exit 1
fi

cp "$EXAMPLE" "$ENV_FILE"

gen_secret() {
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex 32
  else
    python -c "import secrets; print(secrets.token_hex(32))"
  fi
}

replace_generate() {
  local key="$1"
  local value="$2"
  local tmp
  tmp="$(mktemp)"
  # shellcheck disable=SC2155
  local escaped="${value//\\/\\\\}"
  escaped="${escaped//|/\\|}"
  sed "s|^${key}=__GENERATE__|${key}=${escaped}|" "$ENV_FILE" >"$tmp"
  mv "$tmp" "$ENV_FILE"
}

replace_generate "DB_ADMIN_PASSWORD" "$(gen_secret)"
replace_generate "DB_APP_PASSWORD" "$(gen_secret)"
replace_generate "MULTIAGENT_ADMIN_DB_PASSWORD" "$(gen_secret)"
replace_generate "JWT_SECRET" "$(gen_secret)"
replace_generate "MASTER_ENCRYPTION_KEY" "$(gen_secret)"
replace_generate "SERVICE_TOKEN_SECRET" "$(gen_secret)"
replace_generate "SEED_ADMIN_PASSWORD" "$(gen_secret)"

# shellcheck source=/dev/null
source "$ENV_FILE"

sync_db_urls() {
  local tmp
  tmp="$(mktemp)"
  awk -v async_url="postgresql+asyncpg://${POSTGRES_APP_USER}:${DB_APP_PASSWORD}@${POSTGRES_HOST}:${POSTGRES_PORT}/${POSTGRES_DB}" \
    -v sync_url="postgresql+psycopg://${POSTGRES_APP_USER}:${DB_APP_PASSWORD}@${POSTGRES_HOST}:${POSTGRES_PORT}/${POSTGRES_DB}" \
    'BEGIN { replaced_async=0; replaced_sync=0 }
     /^DATABASE_URL=/ { print "DATABASE_URL=" async_url; replaced_async=1; next }
     /^DATABASE_URL_SYNC=/ { print "DATABASE_URL_SYNC=" sync_url; replaced_sync=1; next }
     { print }
     END {
       if (!replaced_async) print "DATABASE_URL=" async_url;
       if (!replaced_sync) print "DATABASE_URL_SYNC=" sync_url;
     }' "$ENV_FILE" >"$tmp"
  mv "$tmp" "$ENV_FILE"
}

sync_db_urls

chmod 600 "$ENV_FILE" 2>/dev/null || true
echo "Created ${ENV_FILE} with generated secrets. Review SIGNUP_MODE and seed email before make up."