import unittest
from markets import script,summarize,countries
class Markets(unittest.TestCase):
    def test_scripts_not_languages(self):
        self.assertEqual(script("купить дом"),"CYRILLIC")
        self.assertEqual(script("خرید ملک"),"ARABIC")
        self.assertEqual(script("ev купить"),"CYRILLIC+LATIN")
        self.assertEqual(script("2026"),"NO_LETTERS")
    def test_aggregate_ctr(self):
        r=summarize([{"key":"one","clicks":1,"impressions":10},{"key":"two","clicks":3,"impressions":30}])
        self.assertEqual(r[0]["ctr"],.1)
        self.assertEqual(r[0]["rows"],2)
    def test_country_validation(self):
        r=countries(b"Country,Clicks,Impressions,Position\nA,10,100,2\nB,1,200,3\n")
        self.assertEqual(r[0]["country"],"B")
        with self.assertRaises(ValueError):countries(b"Country,Clicks,Impressions,Position\nA,10,5,2\n")
