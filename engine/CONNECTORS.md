# Read-only connectors and evidence queue
Python 3.10+. Use credentials supplied privately by the operator; do not commit them.
```sh
python engine/connectors.py gsc sc-domain:example.com --start 2026-11-01 --end 2026-11-30 --dimension query
python engine/connectors.py ga4 123456 --start 2026-11-01 --end 2026-11-30
python engine/connectors.py research "generative engine optimization" --since 2026-09-01
python engine/planner.py /private/query-report.json /private/page-report.json --limit 100
```
GSC_ACCESS_TOKEN and GA4_ACCESS_TOKEN must be valid read-authorized OAuth access tokens for the specific property; no refresh or credential creation. Exit 2 on missing credential, provider failure or unexhausted pagination. Crossref returns bibliographic metadata, not evaluated research conclusions. The planner creates deterministic evidence-linked review tasks, not published changes; it never authorizes writes. Store reports privately. No authenticated live API success claimed.
