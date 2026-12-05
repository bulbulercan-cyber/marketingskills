"""Persistent single-site audit scheduler. Run tick from cron; no writes to the site."""
import argparse
import hashlib
import json
import math
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path
from uuid import uuid4
from crawl import normalized

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (site TEXT PRIMARY KEY, interval_s INTEGER NOT NULL,
 due REAL NOT NULL, token TEXT, lease_until REAL);
CREATE TABLE IF NOT EXISTS runs (token TEXT PRIMARY KEY, site TEXT NOT NULL,
 started REAL NOT NULL, finished REAL, status TEXT NOT NULL, report TEXT, sha256 TEXT);
"""


def connect(path):
    db = sqlite3.connect(path, timeout=15)
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript(SCHEMA)
    return db


def register(path, site, interval):
    site = normalized(site)
    if not 60 <= interval <= 2592000:
        raise ValueError("interval must be 60–2592000 seconds")
    with closing(connect(path)) as db, db:
        db.execute("INSERT INTO jobs VALUES (?,?,?,NULL,NULL) ON CONFLICT(site) DO UPDATE SET interval_s=excluded.interval_s", (site, interval, time.time()))
    return site


def claim(path, timeout):
    now, token = time.time(), uuid4().hex
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("UPDATE runs SET status='expired',finished=? WHERE status='running' AND token IN (SELECT token FROM jobs WHERE lease_until<=?)", (now, now))
        db.execute("UPDATE jobs SET token=NULL,lease_until=NULL WHERE lease_until<=?", (now,))
        row = db.execute("SELECT site FROM jobs WHERE token IS NULL AND due<=? ORDER BY due,site LIMIT 1", (now,)).fetchone()
        if not row:
            return None
        site = row[0]
        db.execute("UPDATE jobs SET token=?,lease_until=? WHERE site=?", (token, now+timeout+30, site))
        db.execute("INSERT INTO runs(token,site,started,status) VALUES(?,?,?,'running')", (token, site, now))
        return site, token


def finish(path, site, token, status, report):
    payload = json.dumps(report, ensure_ascii=False, sort_keys=True, allow_nan=False)
    digest = hashlib.sha256(payload.encode()).hexdigest()
    now = time.time()
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        changed = db.execute("UPDATE jobs SET token=NULL,lease_until=NULL,due=?+interval_s WHERE site=? AND token=? AND lease_until>?", (now, site, token, now)).rowcount
        if changed != 1:
            raise RuntimeError("Lost lease; result rejected")
        db.execute("UPDATE runs SET finished=?,status=?,report=?,sha256=? WHERE token=? AND status='running'", (now, status, payload, digest, token))
    return {"token": token, "site": site, "status": status, "sha256": digest, "report": report}


def tick(path, evidence, limit=20, delay=1.0, timeout=180, allow_loopback=False):
    if not 1 <= limit <= 1000 or not .25 <= delay <= 60 or not 5 <= timeout <= 3600 or not math.isfinite(delay):
        raise ValueError("Invalid crawl limits")
    if Path(path).resolve() == Path(evidence).resolve():
        raise ValueError("Use separate scheduler and evidence databases")
    job = claim(path, timeout)
    if job is None:
        return {"status": "idle"}
    site, token = job
    # Fixed executable and arguments, no shell or arbitrary job code.
    code = 'import json,sys;from crawl import crawl;from pipeline import assess;r=assess(crawl(sys.argv[1],sys.argv[2],int(sys.argv[3]),float(sys.argv[4]),sys.argv[5]=="1"));print(json.dumps(r));sys.exit(r["exitCode"])'
    try:
        result = subprocess.run([sys.executable, '-c', code, site, str(Path(evidence).resolve()), str(limit), str(delay), '1' if allow_loopback else '0'], cwd=Path(__file__).resolve().parent, capture_output=True, text=True, timeout=timeout)
        report = json.loads(result.stdout)
        expected = {0:'no-findings-in-scope',2:'incomplete',3:'findings'}
        if not isinstance(report, dict) or result.returncode not in expected or report.get('status') != expected[result.returncode] or report.get('exitCode') != result.returncode:
            raise ValueError('Invalid child result')
        status = report['status']
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        status, report = 'execution-failed', {'error': type(exc).__name__, 'detail': str(exc)[:500]}
    return finish(path, site, token, status, report)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database', required=True)
    sub = p.add_subparsers(dest='command', required=True)
    add = sub.add_parser('register'); add.add_argument('site'); add.add_argument('--interval', type=int, default=86400)
    run = sub.add_parser('tick'); run.add_argument('--evidence', required=True); run.add_argument('--limit', type=int, default=20); run.add_argument('--delay', type=float, default=1); run.add_argument('--timeout', type=int, default=180)
    sub.add_parser('status')
    args = p.parse_args()
    if args.command == 'register':
        result = {'site': register(args.database, args.site, args.interval)}
    elif args.command == 'tick':
        result = tick(args.database, args.evidence, args.limit, args.delay, args.timeout)
    else:
        with closing(connect(args.database)) as db:
            db.row_factory = sqlite3.Row
            result = {'jobs': [dict(r) for r in db.execute('SELECT site,interval_s,due,lease_until FROM jobs')], 'runs': [dict(r) for r in db.execute('SELECT token,site,started,finished,status,sha256 FROM runs ORDER BY started DESC LIMIT 100')]}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return {'incomplete':2,'findings':3,'execution-failed':1}.get(result.get('status'),0)


if __name__ == '__main__':
    raise SystemExit(main())
