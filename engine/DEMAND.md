# Observed search opportunity ranking
```sh
python engine/demand.py /private/gsc-export.zip --kind query > /private/query-report.json
python engine/demand.py /private/gsc-export.zip --kind page > /private/page-report.json
```
Supports Turkish and English Search Console CSV/ZIP exports. The input SHA-256 is included. Rows with fewer than 100 impressions (configurable) or inadequate peer samples are excluded. Each row is compared with other eligible rows in its average-position band. The gap is a descriptive comparison, not a click forecast, causal estimate, content gap, or identified new customer. Average position mixes devices, geographies, query intent and SERP types; inspect the actual SERP before any changes. Separate query and page exports must not be joined without a joint-dimension report. Export limits may hide demand. No site writes or live API authentication.
Validation: 3 unit tests executed successfully. Two private real Search Console exports were processed; separate recomputation confirmed totals and every emitted relative-click-gap value. No private raw data, site-specific output, or credentials are committed.
