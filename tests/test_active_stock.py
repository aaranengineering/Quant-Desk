import unittest
from active_stock_lab import trade

class ActiveStockTests(unittest.TestCase):
    def test_confirmed_breakout_then_stop(self):
        bars=[[100,102,99,101,1000.]]*13
        bars[2]=[101,104,100,103,1200.]
        bars[3]=[103,104,98,101,1200.]
        self.assertEqual(trade(bars),(103,99))
    def test_no_breakout(self):
        bars=[[100,102,99,101,1000.]]*13
        self.assertIsNone(trade(bars))
if __name__=="__main__":
    unittest.main()
