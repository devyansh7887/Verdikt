#!/bin/bash
set -eu
umask 077
mkdir -p .local
export PATH="$PWD/.local/node/bin:$PWD/.venv/bin:$PATH"
if [ ! -f .env ]; then
  password=$(openssl rand -hex 24)
  cat > .env <<EOF
DATABASE_URL=postgresql+psycopg://verdikt:$password@127.0.0.1:55432/postgres
POSTGRES_PASSWORD=$password
REVIEW_TOKEN=$(openssl rand -hex 32)
INGEST_TOKEN=$(openssl rand -hex 32)
JUDGE_MODE=off
EOF
fi
if ! grep -q '^RECEIPT_KEY=' .env; then
  printf '\nRECEIPT_KEY=%s\n' "$(openssl rand -hex 32)" >> .env
fi
set -a; source .env; set +a
p="$PWD/infra/node_modules/@embedded-postgres/darwin-arm64/native/bin"
if [ ! -f .local/pg/PG_VERSION ]; then
  echo "$POSTGRES_PASSWORD" >.local/pw
  "$p/initdb" -D .local/pg -U verdikt --pwfile=.local/pw --auth=scram-sha-256 -E UTF8 --locale=C
fi
if ! "$p/pg_ctl" -D .local/pg status >/dev/null; then
 "$p/pg_ctl" -D .local/pg -l "$PWD/.local/postgres.log" -o "-h 127.0.0.1 -p 55432 -k '' -c shared_buffers=48MB -c log_min_error_statement=panic -c log_parameter_max_length_on_error=0" start
fi
