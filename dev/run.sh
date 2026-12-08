#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
source ../scripts/common.sh
require_docker
command -v openssl >/dev/null || { echo 'Install OpenSSL first.' >&2; exit 1; }
[ -f .env ] || cp .env.example .env
token=$(openssl rand -hex 32)
sed "s/GENERATE_EVAL_RUNNER_TOKEN/$token/" .env > .env.tmp
chmod 600 .env.tmp
mv .env.tmp .env
write_env LOCAL_UID "$(id -u)"
write_env LOCAL_GID "$(id -g)"
mkdir -p results
# This removes only the developer stack. The Codi app is a different Compose project.
trap 'docker compose --project-name codi-simple-evals down >/dev/null 2>&1 || true' EXIT
if [ "${1-}" = test ]; then
  shift
  docker compose --project-name codi-simple-evals run --build --rm --no-deps --entrypoint pytest evals -p no:cacheprovider "$@"
else
  docker compose --project-name codi-simple-evals run --build --rm evals "$@"
fi
