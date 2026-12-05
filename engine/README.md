# KaiMoi execution engine — v0.1
Additive, dependency-free Node.js 20+ pilot. Upstream skills and MIT license remain unchanged. No website writes.

## Run
From repository root:
```sh
node --test engine/core.test.mjs
node engine/cli.mjs audit engine/examples/observations.json
node engine/cli.mjs enqueue /tmp/marketing-state.json engine/examples/job.json
node engine/cli.mjs run /tmp/marketing-state.json
node engine/cli.mjs status /tmp/marketing-state.json
```
For regression checks, save two audit reports and use `node engine/cli.mjs compare before.json after.json`. Exit 2 means new high-severity findings, unknown evidence or missing coverage. A pass is not proof of site health.

Observations must come from a trusted collector. Fields: URL, integer HTTP status, title (empty if observed absent), canonical (null if observed absent), indexable and robotsAllowed (booleans), hreflang (language-to-URL map, empty if observed absent). Omitted fields are unknown. Findings assume the supplied URLs are intended to be accessible and indexable; review legitimate exclusions. Examples are synthetic.

State is single-host, serialized with a directory lock and atomic rename. If a process is killed while holding the lock, inspect state and remove the stale lock only after confirming no writer is active. Do not put secrets or personal data into jobs. SHA-256 identifies inputs and reports; it does not authenticate observations. Job IDs are idempotency keys; use a new ID for new input. Failed jobs are terminal in this version.

## Not implemented
Live crawler, GSC/GA4 adapters, scheduler, retries, multi-worker leases, production writes, rollback, demand discovery, AI execution, learning, commercial attribution, external evidence validation and live benchmarks. No SEO or commercial uplift is claimed.
