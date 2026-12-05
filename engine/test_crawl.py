"""Integration checks through real TCP/HTTP and SQLite, without mocked fetch."""
import contextlib
import hashlib
import http.server
import json
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from crawl import crawl, fetch


class Integration(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.hits = []
        hits = self.hits
        root = self.root
        class Handler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(root), **kwargs)
            def log_message(self, *args):
                pass
            def do_GET(self):
                hits.append(self.path)
                super().do_GET()
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.site = f"http://127.0.0.1:{self.server.server_port}/"
        self.db = str(self.root / "evidence.sqlite")
        self.html = '<html><head><title>Actual HTTP page</title><link rel="canonical" href="/"></head><body>Live local response</body></html>'
        (self.root / "index.html").write_text(self.html)
        (self.root / "robots.txt").write_text("User-agent: *\nDisallow: /private*\n")
        self.sitemap([self.site])

    def sitemap(self, urls):
        (self.root / "sitemap.xml").write_text("<urlset>" + "".join(f"<url><loc>{u}</loc></url>" for u in urls) + "</urlset>")

    def run_crawl(self, limit=10):
        return crawl(self.site, self.db, limit, .25, True)

    def test_http_and_sqlite_evidence(self):
        result = self.run_crawl()
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["observations"][0]["title"], "Actual HTTP page")
        self.assertEqual(self.hits, ["/robots.txt", "/sitemap.xml", "/"])
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            row = db.execute("SELECT status,sha256 FROM evidence WHERE kind='page'").fetchone()
        self.assertEqual(row, (200, hashlib.sha256(self.html.encode()).hexdigest()))

    def test_robots_prevents_http_request(self):
        self.sitemap([self.site, self.site + "private-secret"])
        r = self.run_crawl()
        self.assertFalse(r["complete"])
        self.assertTrue(any(x["code"] == "ROBOTS_BLOCKED" for x in r["findings"]))
        self.assertNotIn("/private-secret", self.hits)

    def test_real_404_and_noindex(self):
        (self.root / "hidden.html").write_text('<title>Hidden</title><meta name="robots" content="noindex">')
        self.sitemap([self.site, self.site + "missing.html", self.site + "hidden.html"])
        r = self.run_crawl()
        self.assertIn(404, [x["status"] for x in r["observations"]])
        self.assertTrue(any(x["code"] == "NOINDEX" for x in r["findings"]))

    def test_budget_is_partial(self):
        self.sitemap([self.site, self.site + "two", self.site + "three"])
        r = self.run_crawl(1)
        self.assertFalse(r["complete"])
        self.assertEqual(len(r["observations"]), 1)

    def test_private_address_refused_by_default(self):
        with self.assertRaises(ValueError):
            fetch(self.site)
        self.assertEqual(self.hits, [])

    def test_cross_origin_not_fetched(self):
        self.sitemap([self.site, "http://127.0.0.1:1/secret"])
        r = self.run_crawl()
        self.assertFalse(r["complete"])
        self.assertEqual(r["requests"], 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
