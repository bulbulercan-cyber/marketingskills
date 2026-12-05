# Persistent audit scheduler
Run on Python 3.10+ and Node 20+. Register a site, then invoke tick periodically from cron or a process supervisor. A tick claims at most one due job, executes the actual HTTP-to-Node pipeline, and stores the report and SHA-256 in SQLite.
```sh
python engine/monitor.py --database scheduler.sqlite register https://satisofisi.com --interval 86400
python engine/monitor.py --database scheduler.sqlite tick --evidence evidence.sqlite
python engine/monitor.py --database scheduler.sqlite status
```
Exit codes: 0 idle or no findings in scope; 1 execution failure; 2 incomplete; 3 findings. No site writes. Use private databases outside Git. Local filesystems only; SQLite WAL and lease fencing do not establish distributed exactly-once execution. A killed or stalled worker can be retried after lease expiry; external reads may repeat. The subprocess timeout is bounded; DNS and production network access remain unverified. No daemon is installed by these commands.
Four distinct tests ran locally and passed (3.590s): real scheduled HTTP-to-Node pipeline and persisted report hash; eight concurrent claims; lease expiry and stale-result rejection; blocked destination. Recovery tests deliberately expire a local lease; no production crash or commercial result is claimed.
