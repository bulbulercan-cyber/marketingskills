"""Real SQLite concurrency, recovery and HTTP-to-Node scheduling tests."""
import hashlib
import sqlite3
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from test_crawl import Integration
from monitor import register, claim, finish, tick


class Monitor(Integration):
    def state(self):
        return str(self.root / 'scheduler.sqlite')

    def test_real_scheduled_audit(self):
        state = self.state()
        register(state, self.site, 60)
        report = tick(state, self.db, 10, .25, 15, True)
        self.assertEqual(report['status'], 'no-findings-in-scope', report)
        self.assertEqual(tick(state, self.db)['status'], 'idle')
        with closing(sqlite3.connect(state)) as db:
            payload, digest = db.execute('SELECT report,sha256 FROM runs').fetchone()
        self.assertEqual(hashlib.sha256(payload.encode()).hexdigest(), digest)
        self.assertEqual(self.hits, ['/robots.txt','/sitemap.xml','/'])

    def test_concurrent_claim(self):
        state = self.state()
        register(state, self.site, 60)
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: claim(state, 10), range(8)))
        self.assertEqual(sum(x is not None for x in results), 1)

    def test_expired_lease_recovery(self):
        state = self.state()
        register(state, self.site, 60)
        site, old = claim(state, 10)
        with closing(sqlite3.connect(state)) as db, db:
            db.execute('UPDATE jobs SET lease_until=?',(time.time()-1,))
        site, new = claim(state, 10)
        self.assertNotEqual(old,new)
        with self.assertRaises(RuntimeError):
            finish(state, site, old, 'no-findings-in-scope', {})
        finish(state,site,new,'incomplete',{'reason':'recovered'})
        with closing(sqlite3.connect(state)) as db:
            self.assertEqual(db.execute('SELECT status FROM runs ORDER BY started').fetchall(), [('expired',),('incomplete',)])

    def test_real_blocked_destination(self):
        state = self.state()
        register(state,self.site,60)
        report = tick(state,self.db,10,.25,15)
        self.assertEqual(report['status'],'incomplete',report)
        self.assertEqual(self.hits,[])


if __name__ == '__main__':
    unittest.main()
