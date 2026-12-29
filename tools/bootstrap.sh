#!/bin/bash
set -eu
umask 077
mkdir -p .local/node
export PATH="$PWD/.local/node/bin:$PATH" UV_PYTHON_INSTALL_DIR="$PWD/.local/python" UV_NATIVE_TLS=true
if [ ! -x .local/node/bin/npm ]; then
 curl -fsSL --retry 3 https://nodejs.org/dist/v22.16.0/node-v22.16.0-darwin-arm64.tar.gz -o .local/node.tar.gz
 echo "1d7f34ec4c03e12d8b33481e5c4560432d7dc31a0ef3ff5a4d9a8ada7cf6ecc9  .local/node.tar.gz" | shasum -a 256 -c -
 tar xzf .local/node.tar.gz -C .local/node --strip-components=1
fi
uv=.local/bootstrap/bin/uv
test -x "$uv" || python3 -m pip install --target .local/bootstrap uv==0.9.18
test -x .venv/bin/python || "$uv" venv --python 3.12.12
"$uv" pip sync requirements.txt
if ! test -x infra/node_modules/@embedded-postgres/darwin-arm64/native/bin/postgres; then
 npm ci --prefix infra --ignore-scripts --no-audit
fi
if ! cmp -s frontend/package-lock.json .local/frontend.lock; then
 npm ci --prefix frontend --no-audit
 cp frontend/package-lock.json .local/frontend.lock
fi
bash tools/native.sh
