#!/bin/bash
set -eu
set -a; source .env; set +a
export PATH="$PWD/.local/node/bin:$PWD/.venv/bin:$PATH" PYTHONPATH="$PWD/backend:$PWD"
launch(){
 name=$1; shift
 if test -s ".local/$name.pid" && kill -0 "$(cat .local/$name.pid)" 2>/dev/null; then return; fi
 python -c 'import subprocess,sys; f=open(".local/"+sys.argv[1]+".log","w");print(subprocess.Popen(sys.argv[2:],stdin=subprocess.DEVNULL,stdout=f,stderr=f,start_new_session=True).pid)' "$name" "$@" >".local/$name.pid"
}
launch api uvicorn app.api:app --port 8010 --no-access-log
launch worker python -m app.worker
launch web frontend/node_modules/.bin/vite frontend --port 5173 --strictPort
