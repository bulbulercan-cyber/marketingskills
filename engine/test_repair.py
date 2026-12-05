import tempfile
import unittest
from pathlib import Path
from repair import prepare,apply,rollback

class Repair(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/"repo";self.root.mkdir()
        self.page=self.root/"page.html"
        self.original=b"<html><head><title> </title></head><body>Original</body></html>"
        self.page.write_bytes(self.original)
        self.journal=Path(self.tmp.name)/"journal.json"

    def test_apply_rollback_actual_file(self):
        plan=prepare(self.root,"page.html","A & B")
        self.assertEqual(apply(self.root,"page.html","A & B",self.journal,plan["before_sha256"])["status"],"applied")
        self.assertIn(b"<title>A &amp; B</title>",self.page.read_bytes())
        self.assertEqual(rollback(self.journal)["status"],"rolled_back")
        self.assertEqual(self.page.read_bytes(),self.original)
        self.assertEqual(rollback(self.journal)["status"],"already_original")

    def test_stale_source_and_rollback_refusal(self):
        plan=prepare(self.root,"page.html","Title")
        self.page.write_bytes(self.original+b"changed")
        with self.assertRaisesRegex(ValueError,"Source changed"):apply(self.root,"page.html","Title",self.journal,plan["before_sha256"])
        self.page.write_bytes(self.original)
        apply(self.root,"page.html","Title",self.journal,plan["before_sha256"])
        self.page.write_bytes(b"another writer")
        with self.assertRaisesRegex(ValueError,"File changed"):rollback(self.journal)
        self.assertEqual(self.page.read_bytes(),b"another writer")

    def test_escape_and_complex_head_rejected(self):
        outside=Path(self.tmp.name)/"outside.html";outside.write_bytes(self.original)
        (self.root/"link.html").symlink_to(outside)
        for path in ("../outside.html","link.html"):
            with self.assertRaises(ValueError):prepare(self.root,path,"Title")
        self.page.write_bytes(b"<head><!-- <title></title> --></head>")
        with self.assertRaises(ValueError):prepare(self.root,"page.html","Title")
