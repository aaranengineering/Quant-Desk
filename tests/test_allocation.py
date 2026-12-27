import unittest
from quantdesk import synthetic, Risk
from allocation_lab import weights, TRIALS, evaluate

class AllocationTests(unittest.TestCase):
    def test_constraints(self):
        data=synthetic()
        for trial in TRIALS:
            for i in (65,120,300):
                w=weights(trial["id"],data,i,Risk())
                self.assertLessEqual(sum(w.values()),.750000001)
                self.assertTrue(all(0<=v<=.25 for v in w.values()))

    def test_no_future(self):
        data=synthetic()
        for trial in TRIALS:
            self.assertEqual(weights(trial["id"],data,150,Risk()),
                             weights(trial["id"],{n:b[:151] for n,b in data.items()},150,Risk()))

    def test_holdout_rejected(self):
        with self.assertRaisesRegex(ValueError,"Holdout"):
            evaluate(synthetic())

if __name__=="__main__":
    unittest.main()
