# Conservative local repair
Linux/Unix only (fcntl), trusted local checkout, no remote deployment. The operator supplies a verified title, reviews the before hash, and explicitly invokes apply. Only an existing empty title in a simple static HTML head is eligible. Complex templates, missing title, symlinks, stale inputs, and modified rollback targets are refused. Keep the journal private and outside the checkout; it stores the entire before/after text. Atomic replacement and persisted journal are not distributed locking; stop other writers while applying. No automatic changes to live websites, robots policies, or canonical decisions.
```sh
python engine/repair.py prepare /path/to/checkout page.html --approved-title "Verified title"
python engine/repair.py apply /path/to/checkout page.html --approved-title "Verified title" --expected-before SHA_FROM_PREPARE --journal /private/repair.json
python engine/repair.py rollback --journal /private/repair.json
```
