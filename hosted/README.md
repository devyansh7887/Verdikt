# Optional personal report vault

## Acceptance criteria before implementation

Developers can keep their traces local and explicitly back up one encrypted summary snapshot across devices. The baseline is browser-only history. The function must return 404 for a new vault, scope GET, PUT and DELETE to a random bearer capability, reject foreign browser origins, enforce input and write bounds, avoid caching or logging sensitive fields, use only private Blob access, and fail closed when storage is unavailable. Service tests use a memory stub. A live test must independently verify that one key cannot read or delete another key’s synthetic data.

## Storage and access contract

Use a dedicated private Vercel Blob store and Node.js 22 or later. Stage only `api/vault.mjs`, `package.json` and `package-lock.json` from this directory at the root of the website deployment. Connect storage on the server through its project integration. Keep storage credentials out of the client, repository, build files and logs. For API details see the [Node.js runtime](https://vercel.com/docs/functions/runtimes/node-js), [private storage](https://vercel.com/docs/vercel-blob/private-storage) and [Blob SDK](https://vercel.com/docs/vercel-blob/using-blob-sdk).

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
