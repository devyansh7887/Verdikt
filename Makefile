SHELL := /bin/bash
export PATH := $(CURDIR)/.venv/bin:$(CURDIR)/.local/node/bin:$(PATH)
export PYTHONPATH := $(CURDIR)/backend:$(CURDIR)
ifneq (,$(wildcard .env))
include .env
export DATABASE_URL REVIEW_TOKEN INGEST_TOKEN RECEIPT_KEY
endif
.PHONY: setup up migrate smoke archive test-ingest test-worker test-rules test check e2e down
setup:
	bash tools/bootstrap.sh
up: setup
	$(MAKE) migrate
	bash tools/services.sh
	@for i in {1..40}; do curl -fs 127.0.0.1:8010/readyz && curl -fs 127.0.0.1:5173 >/dev/null && exit 0; sleep .5; done; exit 1
migrate:
	.venv/bin/alembic upgrade head
	.venv/bin/alembic current
smoke:
	.venv/bin/python tools/smoke.py
archive:
	python3 -IB tools/check_groundwork.py
	.venv/bin/python tools/smoke.py archive
test-ingest:
	.venv/bin/pytest -q backend/tests/test_{api,ingest,groundwork}.py
test-worker:
	.venv/bin/pytest -q backend/tests/test_worker.py
test-rules:
	.venv/bin/pytest -qs backend/tests/test_rules.py
test:
	.venv/bin/pytest -qs backend/tests
check:
	.venv/bin/ruff check backend sdk_examples tools/smoke.py tools/verify.py tools/review_e2e.py tools/judge_smoke.py tools/offline_judge.py tools/evaluate.py tools/benchmark.py tools/demo_data.py tools/serve_demo.py tools/restore_check.py tools/operations.py tools/prepare_review.py tools/gate_summary.py tools/developer_pilot.py tools/validate_review.py tools/semantic_eval.py tools/replay_release.py tools/drift_study.py tools/transfer_eval.py tools/transfer_capture.py tools/contract_eval.py tools/drift_followup.py
	.venv/bin/mypy --ignore-missing-imports --explicit-package-bases backend/app backend/tests sdk_examples tools/smoke.py tools/verify.py tools/review_e2e.py tools/judge_smoke.py tools/offline_judge.py tools/evaluate.py tools/benchmark.py tools/demo_data.py tools/serve_demo.py tools/restore_check.py tools/operations.py tools/prepare_review.py tools/gate_summary.py tools/developer_pilot.py tools/validate_review.py tools/semantic_eval.py tools/replay_release.py tools/drift_study.py tools/transfer_eval.py tools/transfer_capture.py tools/contract_eval.py tools/drift_followup.py
	.local/node/bin/npm --prefix frontend run build
e2e:
	cd frontend && npm run e2e
down:
	bash tools/stop.sh
verify:
	.venv/bin/python tools/verify.py
.PHONY: test-review review-training review-e2e
test-review:
	.venv/bin/pytest -q backend/tests/test_review*.py
review-training:
	.venv/bin/python -m app.review training
review-e2e:
	.venv/bin/python tools/review_e2e.py
.PHONY: test-judge judge-smoke
test-judge:
	JUDGE_MODE=off VERDIKT_PAID_APPROVAL=false .venv/bin/pytest -q backend/tests/test_{judge,provider}.py
judge-smoke:
	@set -a; source .env; set +a; .venv/bin/python tools/judge_smoke.py
.PHONY: judge-demo
judge-demo:
	.venv/bin/python tools/offline_judge.py

.PHONY: collect-local test-collect
collect-local:
	.venv/bin/python -m sdk_examples.collect
test-collect:
	.venv/bin/pytest -q backend/tests/test_receipts.py backend/tests/test_collect.py
.PHONY: evaluate-offline test-metrics test-gate
evaluate-offline:
	.venv/bin/python tools/evaluate.py
test-metrics:
	.venv/bin/pytest -q backend/tests/test_metrics.py backend/tests/test_reports.py
test-gate:
	.venv/bin/pytest -q backend/tests/test_gate.py
	bin/verdikt compare --base v1 --candidate v2 --require-all --manifest .local/pilot.json --format json > .local/gate.json; result=$$?; .venv/bin/python tools/gate_summary.py > .local/gate-summary.md || exit 2; exit $$result
.PHONY: demo benchmark restore-check demo-test
demo:
	.venv/bin/python tools/demo_data.py
	cd frontend && ./node_modules/.bin/vite build demo --outDir ../../.local/demo --base ./ --emptyOutDir
	.venv/bin/python tools/replay_release.py
	.venv/bin/python -c "import shutil; shutil.make_archive('.local/verdikt-replay', 'zip', '.local/demo')"
	.venv/bin/python tools/serve_demo.py
demo-test: demo
	cd frontend && WITH_DEMO=1 ./node_modules/.bin/playwright test demo.spec.ts diagnosis.spec.ts preferences.spec.ts trace-compare.spec.ts semantic-demo.spec.ts
benchmark:
	.venv/bin/python tools/benchmark.py
restore-check:
	.venv/bin/python tools/restore_check.py

.PHONY: operations
operations:
	.venv/bin/python tools/operations.py

.PHONY: prepare-review
ROUND ?= 2
prepare-review:
	.venv/bin/python tools/prepare_review.py --round $(ROUND)

.PHONY: validate-review
validate-review:
	.venv/bin/python tools/validate_review.py

.PHONY: semantic-eval extended-study
semantic-eval:
	.venv/bin/python tools/semantic_eval.py
extended-study:
	.venv/bin/python -m sdk_examples.extended

.PHONY: transfer-eval drift-study test-alfred
transfer-eval:
	.venv/bin/python -m tools.transfer_eval --check --timing
	.venv/bin/python -m tools.transfer_capture
drift-study:
	@mkdir -p .local/transfer
	.venv/bin/python -m tools.drift_study > .local/transfer/drift.json
	@cat .local/transfer/drift.json
test-alfred:
	@test -n "$$ALFRED_REPO" && test -n "$$JAVA_HOME" || { echo 'Set ALFRED_REPO and JAVA_HOME (JDK 21). See eval/alfred.md.'; exit 2; }
	.venv/bin/pytest -q backend/tests/test_alfred.py

.PHONY: contract-eval drift-followup
contract-eval:
	.venv/bin/python -m tools.contract_eval --check
drift-followup:
	@mkdir -p .local/semantic
	.venv/bin/python -m tools.drift_followup > .local/semantic/drift.json
	@cat .local/semantic/drift.json

.PHONY: platform platform-test
platform:
	.venv/bin/python tools/demo_data.py
	cd frontend && ./node_modules/.bin/vite build platform --outDir ../../.local/platform/web --base ./ --emptyOutDir
	node hosted/build-engine.mjs
	.venv/bin/python -m tools.platform_release
platform-test: platform
	PYTHONPATH=sdk/src:backend:. .venv/bin/pytest -q sdk/tests
	.venv/bin/ruff check sdk/src sdk/tests sdk/starter.py tools/browser_parity.py tools/platform_release.py
	MYPYPATH=sdk/src:backend .venv/bin/mypy --ignore-missing-imports --explicit-package-bases sdk/src sdk/tests sdk/starter.py tools/browser_parity.py tools/platform_release.py
	npm ci --prefix hosted --ignore-scripts --no-fund --no-audit
	npm test --prefix hosted
	.venv/bin/python -m tools.browser_parity
	mkdir -p .local/platform/sdk-run
	cd .local/platform/sdk-run && PYTHONPATH="$(CURDIR)/sdk/src" "$(CURDIR)/.venv/bin/python" "$(CURDIR)/sdk/starter.py"
	cd frontend && WITH_PLATFORM=1 WITH_PARITY=1 ./node_modules/.bin/playwright test --config=platform.config.ts
