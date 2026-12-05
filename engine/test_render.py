"""Real Chromium and TCP HTTP checks, with actual JavaScript execution."""
import unittest
from test_crawl import Integration
from render import render

class Browser(Integration):
    def test_js_changes_dom(self):
        (self.root/"index.html").write_text('<html><head><title>Static</title><script src="/script.js"></script></head><body>Text</body></html>')
        (self.root/"script.js").write_text("document.title='Rendered';")
        r=render(self.site,8,.25,500,True)
        self.assertEqual(r["static"]["title"],"Static")
        self.assertEqual(r["dom"]["title"],"Rendered")
        self.assertIn("/script.js",self.hits)
    def test_blocked_cross_origin_and_robots(self):
        (self.root/"index.html").write_text('<html><head><title>Safe</title></head><body><img src="/private-secret"><img src="http://127.0.0.1:1/external"></body></html>')
        r=render(self.site,8,.25,500,True)
        self.assertFalse(r["complete"])
        self.assertNotIn("/private-secret",self.hits)
        self.assertGreaterEqual(len(r["blocked"]),2)
