"""Exercise the actual collector and Node process, with no mocked functions."""
from test_crawl import Integration
from pipeline import assess


class Pipeline(Integration):
    def test_pipeline_clean(self):
        report = assess(self.run_crawl())
        self.assertEqual(report["status"], "no-findings-in-scope", report)
        self.assertEqual(report["audit"]["coverage"], [self.site])

    def test_pipeline_findings(self):
        self.sitemap([self.site, self.site + "missing.html"])
        report = assess(self.run_crawl())
        self.assertEqual(report["exitCode"], 3, report)
        self.assertTrue(any(x["code"] == "HTTP_STATUS" for x in report["audit"]["findings"]))

    def test_pipeline_incomplete(self):
        self.sitemap([self.site, self.site + "private-secret"])
        report = assess(self.run_crawl())
        self.assertEqual(report["exitCode"], 2, report)
