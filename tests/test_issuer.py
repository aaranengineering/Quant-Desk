import unittest
from issuer_screen import month_list, simulate

class IssuerTests(unittest.TestCase):
    def test_calendar(self):
        self.assertEqual(month_list(202011,202102),[202011,202012,202101,202102])

    def test_fee_and_exposure(self):
        dates=[202001,202002,202003]
        data={"asset":{d:.01 for d in dates}}
        low=simulate(data,dates,{"asset":.75},15)
        high=simulate(data,dates,{"asset":.75},30)
        self.assertGreater(low["final"],high["final"])
        self.assertAlmostEqual(low["cost_usd"],1.125)
        with self.assertRaises(ValueError):
            simulate(data,dates,{"asset":1.1},15)

if __name__=="__main__":
    unittest.main()
