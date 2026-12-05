import unittest
from connectors import period, gsc, ga4
from planner import plan
from unittest.mock import patch

class Connectors(unittest.TestCase):
    def test_invalid_ranges(self):
        for a,b in [("2026-12-01","2026-11-01"),("2020-01-01","2026-01-01")]:
            with self.assertRaises(ValueError):period(a,b)
    def test_no_credentials_no_network(self):
        with patch.dict("os.environ",{},clear=True):
            with self.assertRaisesRegex(ValueError,"GSC_ACCESS_TOKEN"):gsc("sc-domain:example.com","2026-11-01","2026-11-30","query")
            with self.assertRaisesRegex(ValueError,"GA4_ACCESS_TOKEN"):ga4("123","2026-11-01","2026-11-30")
    def test_invalid_property(self):
        with self.assertRaises(ValueError):ga4("https://example.com","2026-11-01","2026-11-30")

class Planner(unittest.TestCase):
    def test_evidence_priority_and_dedupe(self):
        q={"kind":"query","source_sha256":"source","opportunities":[{"key":"a","relative_click_gap":2},{"key":"b","relative_click_gap":4}]}
        a={"collection":{"site":"https://example.com","errors":[]},"audit":{"findings":[{"url":"https://example.com","code":"NOINDEX","severity":"high","detail":"observed"}]}}
        r=plan([q,q,a],2)
        self.assertEqual(r["total_candidates"],3)
        self.assertEqual(r["tasks"][0]["kind"],"seo_NOINDEX")
        self.assertEqual(r["tasks"][1]["target"],"b")
        self.assertTrue(all(not t["write_authorized"] for t in r["tasks"]))
    def test_missing_audit(self):
        r=plan([{"collection":{"site":"https://example.com","errors":[{"error":"network"}]},"audit":None}])
        self.assertEqual(r["tasks"][0]["priority"],0)
    def test_empty_not_success(self):
        self.assertEqual(plan([])["total_candidates"],0)
        with self.assertRaises(ValueError):plan([{}])
