import unittest
from dataclasses import replace
from quantdesk import synthetic,Risk
from shock_lab import event_score,weights,TRIALS,HOLD,evaluate

class ShockTests(unittest.TestCase):
    def test_occurrence_without_future(self):
        d=synthetic()
        bars=d["SIM_A"]
        j=100
        bars[j]=replace(bars[j],open=bars[j-1].close*.80)
        self.assertLess(event_score(bars,j),-2)
        ident="overnight-shock-reversal-v4"
        self.assertIn("SIM_A",weights(ident,{"SIM_A":bars},j,Risk()))
        self.assertEqual(weights(ident,{"SIM_A":bars},j,Risk()),weights(ident,{"SIM_A":bars[:j+1]},j,Risk()))

    def test_risk_targets(self):
        data=synthetic()
        for ident in TRIALS:
            for i in (63,110,300):
                w=weights(ident,data,i,Risk())
                self.assertLessEqual(sum(w.values()),.750000001)
                self.assertTrue(all(0<=x<=.25 for x in w.values()))

    def test_holdout_rejected(self):
        with self.assertRaisesRegex(ValueError,"Holdout"):
            evaluate(synthetic())

if __name__=="__main__":
    unittest.main()
