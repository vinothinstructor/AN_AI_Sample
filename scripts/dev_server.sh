#!/usr/bin/env bash
# Dev server launcher — sets sane defaults and runs uvicorn with reload.
# Idempotent: safe to run multiple times.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(dirname "$SCRIPT_DIR")"

# Source .env if it exists (for local overrides)
if [[ -f "$BACKEND_DIR/.env" ]]; then
    set -a
    # shellcheck source=/dev/null
    source "$BACKEND_DIR/.env"
    set +a
fi

# Defaults (overridden by .env or shell environment)
export ANALYTICS_AI_ENVIRONMENT="${ANALYTICS_AI_ENVIRONMENT:-local}"
export ANALYTICS_AI_LOG_LEVEL="${ANALYTICS_AI_LOG_LEVEL:-DEBUG}"
export ANALYTICS_AI_KEYCLOAK_JWKS_URI="${ANALYTICS_AI_KEYCLOAK_JWKS_URI:-http://localhost:8080/realms/dev/protocol/openid-connect/certs}"
export ANALYTICS_AI_KEYCLOAK_ISSUER="${ANALYTICS_AI_KEYCLOAK_ISSUER:-http://localhost:8080/realms/dev}"
export ANALYTICS_AI_KEYCLOAK_AUDIENCE="${ANALYTICS_AI_KEYCLOAK_AUDIENCE:-analytics-ai}"

echo "Starting Analytics AI Backend (dev mode)"
echo "  Environment: $ANALYTICS_AI_ENVIRONMENT"
echo "  Log level:   $ANALYTICS_AI_LOG_LEVEL"
echo "  Keycloak:    $ANALYTICS_AI_KEYCLOAK_ISSUER"
echo ""

cd "$BACKEND_DIR"
exec uv run uvicorn app.main:app \
    --host 0.0.0.0 \
    --port 8000 \
    --reload \
    --log-level warning
