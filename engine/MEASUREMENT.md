# Observed measurement and change tracking
```sh
python engine/measurement.py /private/gsc-export.zip --days 28
python engine/changes.py /private/before.json /private/after.json
```
Measurement requires two equal consecutive daily windows and refuses missing dates. CTR is computed from sums; no causal, revenue or conversion inference. Change tracking compares distinct chronological crawls of the same site; unmatched pages are not classified as deletions or new pages. Recurring snapshots can use the existing monitor for owned or explicitly trusted public origins.
