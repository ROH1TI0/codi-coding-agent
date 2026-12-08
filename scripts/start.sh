#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/common.sh
usage() {
  printf '%s\n' 'Usage: ./scripts/start.sh [EXISTING_PROJECT_FOLDER]' '       ./scripts/start.sh --choose-project' '' 'First launch opens the included demo; choose your project in the UI. Later launches reuse the last folder.' 'Changing the connected folder restarts the app; finish any active task first.'
}
choose=false
project=''
case "${1-}" in
  --help|-h) usage; exit 0 ;;
  --choose-project) [ "$#" -eq 1 ] || { usage >&2; exit 2; }; choose=true ;;
  --project) [ "$#" -eq 2 ] || { usage >&2; exit 2; }; project=$2 ;;
  '') ;;
  -*) usage >&2; exit 2 ;;
  *) [ "$#" -eq 1 ] || { usage >&2; exit 2; }; project=$1 ;;
esac
require_docker
if [ -f .codi/project-path ]; then IFS= read -r previous < .codi/project-path || true; else previous=''; fi
if [ -z "$project" ] && [ "$choose" = false ] && [ -n "$previous" ] && [ -d "$previous" ]; then project=$previous; fi
if [ -z "$project" ] && [ "$choose" = false ] && [ -d Calculator ]; then project="$PWD/Calculator"; fi
if [ -z "$project" ]; then
  if [ "$(uname -s)" = Darwin ]; then
    initial=${previous:-$HOME}
    [ -d "$initial" ] || initial=$HOME
    if ! project=$(osascript scripts/choose-project.applescript "$initial"); then
      echo 'Folder selection cancelled. Your connected project was not changed.'
      exit 0
    fi
  elif [ -t 0 ]; then
    read -r -p 'Existing project folder: ' project
  else
    usage >&2; exit 2
  fi
fi
case "$project" in '~/'*) project="$HOME/${project:2}" ;; esac
case "$project" in *$'\n'*|*$'\r'*) echo 'Choose a folder without line breaks in its path.' >&2; exit 2 ;; esac
[ -d "$project" ] || { echo "Folder does not exist: $project" >&2; exit 2; }
project=$(cd -- "$project" && pwd -P)
name=${project##*/}
[ -n "$name" ] || { echo 'Choose a project folder rather than the filesystem root.' >&2; exit 2; }
ensure_idle
command -v openssl >/dev/null || { echo 'Install OpenSSL to generate local access tokens.' >&2; exit 1; }
[ -f .env ] || cp .env.example .env
app_token=$(openssl rand -hex 32)
runner_token=$(openssl rand -hex 32)
sed -e "s/GENERATE_APP_TOKEN/$app_token/" -e "s/GENERATE_RUNNER_TOKEN/$runner_token/" .env > .env.tmp
chmod 600 .env.tmp
mv .env.tmp .env
write_env LOCAL_UID "$(id -u)"
write_env LOCAL_GID "$(id -g)"
write_env CODI_PROJECT_DIR "$project"
write_env CODI_PROJECT_NAME "$name"
mkdir -p .codi
chmod 700 .codi
printf '%s\n' "$project" > .codi/project-path
chmod 600 .codi/project-path
# The tiny Mac companion serves folder names to the UI and reconnects selected projects.
if [ "$(uname -s)" = Darwin ]; then
  command -v python3 >/dev/null || { echo 'Install Python 3 to enable project selection from the UI.' >&2; exit 1; }
  python3 scripts/desktop.py --ensure
  write_env CODI_DESKTOP_TOKEN "$(cat .codi/desktop-token)"
fi
docker compose up --build -d
printf '\nConnected project: %s\nOpen http://127.0.0.1:8001 (or your CODI_PORT).\nLocal access opens automatically; no access token entry is needed.\n' "$project"
