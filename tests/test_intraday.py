import unittest
from intraday_lab import trade_index,expected
class IntradayTests(unittest.TestCase):
    def test_regular_session(self):
        self.assertEqual(len(expected({"date":"2020-07-01","open":"09:30","close":"16:00"})),13)
    def test_last_half_hour(self):
        bars=[[100,102,99,101]]*13
        self.assertEqual(trade_index("last_half_hour",bars,100),12)
        self.assertIsNone(trade_index("last_half_hour",bars,102))
    def test_breakout_only_next_bar(self):
        bars=[[100,102,99,101]]*13
        bars[2]=[101,104,100,103]
        self.assertEqual(trade_index("opening_range_breakout",bars,100),3)
    def test_early_close_skipped(self):
        self.assertIsNone(trade_index("last_half_hour",[[1,2,.9,1.1]]*7,1))
if __name__=="__main__":
    unittest.main()
