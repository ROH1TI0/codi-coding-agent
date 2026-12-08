#!/usr/bin/env bash
# Shared launcher helpers; never execute the contents of .env as shell code.
require_docker() {
  command -v docker >/dev/null || { echo 'Install Docker Desktop first.' >&2; exit 1; }
  docker info >/dev/null 2>&1 || { echo 'Start Docker Desktop, then run this command again.' >&2; exit 1; }
}
write_env() {
  local key=$1 value=$2 temporary
  # Compose single-quoted values keep dollar signs and spaces literal.
  value=${value//\'/\\\'}
  temporary=$(mktemp .env.XXXXXX)
  awk -v key="$key" 'index($0,key "=")!=1' .env > "$temporary"
  printf "%s='%s'\n" "$key" "$value" >> "$temporary"
  chmod 600 "$temporary"
  mv "$temporary" .env
}
ensure_idle() {
  local container
  container=$(docker ps --filter label=com.docker.compose.project=codi-simple --filter label=com.docker.compose.service=codi --format '{{.ID}}')
  if [ -n "$container" ]; then
    docker exec -i "$container" python - <<'PY'
import json,os,sys,urllib.request
request=urllib.request.Request('http://127.0.0.1:8000/api/config',headers={'Authorization':'Bearer '+os.environ['CODI_API_TOKEN']})
try:
    state=json.load(urllib.request.urlopen(request,timeout=4))
    locked=state.get('active_task',state['locked'])
except Exception:
    sys.exit('Could not check Codi. Stop its container before changing projects.')
if locked:
    sys.exit('Finish or stop the active Codi task before changing projects.')
PY
  fi
}
