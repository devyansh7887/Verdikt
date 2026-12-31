# Hosted workspace

The public debugger has three independent storage modes. Browser imports stay local by default. Signed-in users can opt into a PostgreSQL feed of SDK reports. The independent encrypted vault can move browser summaries between devices. Account recovery never reveals vault keys.

### Deploy and operate

Run `make up` from the root on the supported macOS toolchain, install Chromium for Playwright, then run `make platform-test`. It builds the UI and compiles the same TypeScript analyzer used in the browser into the Node functions. The test server requires loopback PostgreSQL with database creation privileges and uses a random test database. Its lifecycle is isolated from the Python service. CI uses no production database or hosted storage credentials.

Connect a dedicated PostgreSQL database to the Vercel production project. Supply a pooled TLS URL through the server-only `POSTGRES_URL` variable or the Vercel integration’s `DATABASE_URL`. The service requires certificate validation. Use a role limited to this database with permission to create its schema and tables. Never put credentials into the Vite project. The first authenticated operation or signup creates `verdikt_live` under an advisory transaction lock. Without configuration the site explains how to continue locally. There is no provider or model dependency.

For release, `make platform` writes the asset manifest. `python -m tools.platform_release --package` verifies it and emits the explicit website and function file list for deployment. Serve `public/` and install the pinned Node dependencies at the deployment root. Keep the Python service, generated traces, tests and local configuration out of the deployment.

### Personal account API

The browser sends same-origin POST requests with JSON and `X-Verdikt: 1` to `/api/account`. The service stores salted scrypt password verifiers and digests of session, recovery and ingestion secrets. The secure host-only HttpOnly cookie expires after seven days. Up to five sessions and five write-only stream keys may be active. Use a unique password and store the one-time recovery code securely. Recovery rotates the code and invalidates all sessions and stream keys. There is no email recovery, SSO, MFA, team sharing or administrator recovery UI. Account deletion verifies the password and cascades to keys, reports and sessions.

### Ingestion and limits

- POST `/api/ingest` with `Authorization: Bearer <stream key>` and `Content-Type: application/json`. Prefer the [SDK](../sdk/README.md) so unsupported data is removed before transport. Direct callers must sanitise their own data. Send one complete trace, at most 512 spans and 256 KiB. Supply a single root, complete parent and dependency links, hex IDs and nanosecond timestamps. Partial graphs are rejected before reserving an ID.
- The service stores only a normalised report up to 128 KiB. Names, timing, status, error types, file locations, dependencies, repository and revision may remain. Reports use metadata-only analysis and are readable by the service. They do not include raw OTLP or tool content. A key grants upload access including the ability to displace older reports by filling the feed. Revoke lost keys promptly.
- Identical reports under the same account and trace ID return success with `duplicate: true`. Conflicting reports return 409. Separate accounts can use the same ID. The last 50 reports are retained. Reports age out of reads at 14 days and expired records are purged on subsequent activity. Provider backups can have separate retention.
- The receiver uses short PostgreSQL transactions and serialises mutations by account. Per-minute limits are 120 ingestion requests, 150 authenticated workspace requests and 24 credential attempts per IP, plus 12 attempts per username. HTTP 429 indicates a cooldown. These limits are shared behind NAT. The SDK retries transient delivery failure once and keeps a local file. There is no durable background spool. Free database capacity, cold starts and polling constrain throughput. No sustained hosted load or availability target has been established.
- To exercise a release, use the [cloud integration test](../frontend/tests/cloud.spec.ts) with disposable identities and the generated starter only. Verify recovery, session expiry or revocation, cross-account isolation and actual SDK delivery. Never use a personal trace or token in CI.

## Optional personal report vault

## Acceptance criteria before implementation

Developers can keep their traces local and explicitly back up one encrypted summary snapshot across devices. The baseline is browser-only history. The function must return 404 for a new vault, scope GET, PUT and DELETE to a random bearer capability, reject foreign browser origins, enforce input and write bounds, avoid caching or logging sensitive fields, use only private Blob access, and fail closed when storage is unavailable. Service tests use a memory stub. A live test must independently verify that one key cannot read or delete another key’s synthetic data.

## Storage and access contract

Use a dedicated private Vercel Blob store and Node.js 22 or later. The release manifest includes `api/vault.mjs` and its pinned dependencies. Connect storage on the server through its project integration. Keep storage credentials out of the client, repository, build files and logs. For API details see the [Node.js runtime](https://vercel.com/docs/functions/runtimes/node-js), [private storage](https://vercel.com/docs/vercel-blob/private-storage) and [Blob SDK](https://vercel.com/docs/vercel-blob/using-blob-sdk).

The browser generates a 256-bit random secret. Derive separate authentication and encryption keys from it. Never send the root or encryption key to the function. Use TLS and send the separate authorization capability as `Authorization: Bearer <64 lowercase hexadecimal characters>`. Anyone with that bearer can read the ciphertext, overwrite it or delete it. Anyone with the root secret can do all of that and decrypt it. Protect it like a password. There is no recovery service, account roster or list API.

The function hashes the bearer into an object name and accepts no path input. There is one snapshot per capability. A new random key addresses an empty namespace. Use `/api/vault` without query parameters.

| Method | Input | Result |
| --- | --- | --- |
| PUT | JSON with exactly `iv` and `data`, both padded standard base64 where applicable | 200 and `{"ok":true}` |
| GET | No body | 200 and the encrypted envelope, or 404 if absent |
| DELETE | No body | 200 and `{"ok":true}` |

Use a new random 12-byte IV for every AES-GCM encryption. The 48 KiB data limit includes the 16-byte authentication tag. The client should send only a small report summary after an explicit user action. Only the envelope shape and size are visible to this service. It cannot check the contents or prove a caller encrypted them. Verify integrity and validate the decrypted fields in the client before use. Object sizes, timing and access metadata can be visible to the host.

Each save replaces the previous snapshot, including after concurrent edits. Expiry starts over on every save and occurs at the UTC midnight after 14 full days under the [Blob expiry policy](https://vercel.com/docs/vercel-blob/using-blob-sdk). Deleting a saved snapshot leaves local history untouched.

A missing bearer is a 401. Cross-origin browser access returns 403. Malformed input returns 400, 413 or 415. Storage errors return 503 without exposing provider diagnostics. The function permits at most eight writes per workspace per minute on one warm instance. A 429 includes a retry delay. These local burst limits reset on cold starts. They cannot enforce a global budget or block distributed abuse. Configure project-wide traffic controls before broader use. If the host exhausts its quota, continue debugging locally.

## Local verification

From the repository root run the following commands.

```sh
npm ci --prefix hosted --ignore-scripts --no-audit --no-fund
npm test --prefix hosted
```

The six tests exercise the Vercel-style handler with an in-memory substitute for private Blob. They require no account or model. For a production smoke test use an entirely new temporary vault and synthetic summary. Verify restore from another browser profile using the same secret, absence under a second fresh key, replacement and deletion of the synthetic snapshot. Do not print credentials or test with personal traces.
