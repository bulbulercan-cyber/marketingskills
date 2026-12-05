# HTTP → SEO audit pipeline

Python 3.10+ and Node.js 20+, standard libraries only.

```sh
python engine/pipeline.py https://satisofisi.com --database evidence.sqlite --limit 20 --delay 1 > report.json
```

The collector performs real HTTP GETs, stores per-attempt evidence in SQLite and passes observed page metadata to the Node.js audit. The combined result has exit 0 only for no findings in the observed scope, exit 2 for incomplete collection or unknown checks, and exit 3 for observed findings. Exit 0 is not a claim of search index status or SEO success. If there are no page observations, the audit is null, not an invented clean audit.

## Executed checks, 2026-12-05

- Node v22.16.0: `node --test engine/core.test.mjs` — 10/10 passed; deterministic unit tests use test inputs, not live site data.
- Python 3.13.5: `cd engine && python -m unittest -v test_crawl` — 6/6 passed, real local HTTP and SQLite, no network mocks.
- Three additional pipeline integration checks passed (3.299 s):
```sh
cd engine
python -m unittest -v test_pipeline.Pipeline.test_pipeline_clean test_pipeline.Pipeline.test_pipeline_findings test_pipeline.Pipeline.test_pipeline_incomplete
```
These run the real Python collector, SQLite and a real Node subprocess against a controlled local HTTP server. They cover clean observations, HTTP findings, and incomplete evidence. They do not establish production performance.
- Actual external attempt to satisofisi.com: exit 2, zero observed pages, DNS resolution error. No external network success or marketing uplift claimed.

The pipeline is the new combined entry point. The older CRAWLER.md describes the collector alone. The legacy regression gate compares newly introduced errors; it is not a health gate. The new pipeline does not allow existing findings to be treated as clean. Scheduling, browser rendering, commercial analytics, authentication and self-learning are not implemented.
