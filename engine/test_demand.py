"""Unit tests for numeric validation; real customer exports are not committed."""
import unittest
from demand import parse, analyze


class Demand(unittest.TestCase):
    def test_malformed_rows_rejected(self):
        head = 'Top queries,Clicks,Impressions,Position\n'
        for body in ('x,5,4,2\n','x,1,100,nan\n','x,1,100,0\n','x,1,100,2\nx,1,100,2\n','x,1,100,2,extra\n'):
            with self.subTest(body=body), self.assertRaises(ValueError):
                parse((head+body).encode(),'query')

    def test_insufficient_peer_sample_no_opportunity(self):
        data = parse(b'Top queries,Clicks,Impressions,Position\nx,0,1000,2\ny,100,1000,2\n','query')
        self.assertEqual(analyze(data)['opportunity_count'],0)

    def test_leave_one_out(self):
        data = [{'key':str(n),'clicks':10 if n else 0,'impressions':200,'position':2} for n in range(6)]
        result = analyze(data)['opportunities']
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]['relative_click_gap'],10)
        self.assertEqual(result[0]['peer_impressions'],1000)


if __name__=='__main__':
    unittest.main()
