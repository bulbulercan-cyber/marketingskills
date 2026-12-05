import unittest
from datetime import date,timedelta
from test_crawl import Integration
from changes import compare as changes
from measurement import compare,parse

class Change(Integration):
    def test_real_changed_page(self):
        before=self.run_crawl()
        (self.root/"index.html").write_text(self.html.replace("Actual HTTP page","Changed title"))
        after=self.run_crawl()
        r=changes(before,after)
        self.assertEqual(r["matched_pages"],1)
        self.assertTrue(any(x["field"]=="title" and x["after"]=="Changed title" for x in r["observed_changes"]))
    def test_partial_coverage_not_deletion(self):
        (self.root/"other.html").write_text(self.html)
        self.sitemap([self.site,self.site+"other.html"])
        r=changes(self.run_crawl(),self.run_crawl(1))
        self.assertEqual(r["only_observed_before"],[self.site+"other.html"])
        self.assertFalse(r["complete"])

class Measurement(unittest.TestCase):
    def test_equal_windows_and_missing_day(self):
        start=date(2026,1,1)
        r={start+timedelta(days=n):(10 if n<7 else 20,100,2) for n in range(14)}
        out=compare(r,7)
        self.assertEqual(out["delta"]["clicks_pct"],100)
        self.assertEqual(out["delta"]["ctr_percentage_points"],10)
        self.assertFalse(out["causal_effect_verified"])
        del r[start]
        with self.assertRaisesRegex(ValueError,"Missing days"):compare(r,7)
    def test_invalid_row(self):
        with self.assertRaises(ValueError):parse(b"Date,Clicks,Impressions,Position\n2026-01-01,20,10,1\n")
