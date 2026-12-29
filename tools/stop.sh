#!/bin/bash
set -eu
for service in web api worker demo; do
  if test -f ".local/$service.pid"; then
    pid=$(cat ".local/$service.pid")
    case "$(ps -p "$pid" -o command= || true)" in
      *"app.api:app"*|*"app.worker"*|*"vite frontend"*|*"http.server 5175"*".local/demo"*) kill "$pid";;
    esac
  fi
done
p=infra/node_modules/@embedded-postgres/darwin-arm64/native/bin
if "$p/pg_ctl" -D .local/pg status >/dev/null; then "$p/pg_ctl" -D .local/pg stop -m fast; fi
