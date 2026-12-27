import unittest
from quantdesk import Risk, run, synthetic
from research_lab import compute_weights, evaluate, digest, TRIALS

class LabTests(unittest.TestCase):
    def test_research_cannot_read_holdout(self):
        with self.assertRaisesRegex(ValueError,"Holdout"):
            evaluate(synthetic())

    def test_signal_caps(self):
        d=synthetic()
        for trial in TRIALS:
            for i in (252,300,365):
                weights=compute_weights(trial["id"],d,i,Risk())
                self.assertLessEqual(sum(weights.values()),.750000001)
                self.assertTrue(all(0<=w<=.25 for w in weights.values()))

    def test_arbitrary_signal_cannot_bypass_risk(self):
        with self.assertRaisesRegex(RuntimeError,"risk limits"):
            run(synthetic(),signal_fn=lambda d,i,r:{"SIM_A":1.0})

    def test_digest_stable(self):
        self.assertEqual(digest(synthetic())[1],digest(synthetic())[1])

if __name__=="__main__":
    unittest.main()
