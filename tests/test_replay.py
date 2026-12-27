import dataclasses
import tempfile
import unittest
from pathlib import Path
from quantdesk import Bar, Risk, synthetic, run, targets, validate, export

class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.data=synthetic()

    def test_deterministic(self):
        self.assertEqual(run(self.data),run(synthetic()))

    def test_cash_and_positions(self):
        r=run(self.data)
        self.assertTrue(r["fills"])
        self.assertTrue(all(p["cash"]>=-1e-7 and p["positions"]<=3 for p in r["equity"]))
        self.assertTrue(all(f["signal_session"] < f["session"] for f in r["fills"]))

    def test_no_lookahead(self):
        original=run(self.data)
        shortened={n:b[:240] for n,b in self.data.items()}
        partial=run(shortened)
        self.assertEqual(original["equity"][:len(partial["equity"])],partial["equity"])
        self.assertEqual([f for f in original["fills"] if f["session"]<=partial["equity"][-1]["session"]],partial["fills"])

    def test_caps(self):
        for i in range(63,350):
            w=targets(self.data,i,63,Risk())
            self.assertLessEqual(sum(w.values()),.75000001)
            self.assertTrue(all(0<wgt<=.25 for wgt in w.values()))

    def test_stale_missing_duplicate_invalid(self):
        missing={**self.data, "SIM_A":self.data["SIM_A"][:-1]}
        with self.assertRaises(ValueError): validate(missing)
        dup={**self.data,"SIM_A":[self.data["SIM_A"][0]]+self.data["SIM_A"]}
        with self.assertRaises(ValueError): validate(dup)
        invalid=self.data["SIM_A"][:]
        invalid[2]=dataclasses.replace(invalid[2],close=0)
        with self.assertRaises(ValueError): validate({**self.data,"SIM_A":invalid})

    def test_drawdown_halt(self):
        result=run(self.data,Risk(max_drawdown=.005))
        self.assertTrue(result["metrics"]["risk_halted"])
        self.assertEqual(result["equity"][-1]["positions"],0)
        halted=[p for p in result["equity"] if p["halted"]]
        self.assertTrue(halted)
        last=halted[0]["session"]
        self.assertFalse(any(f["side"]=="BUY" and f["session"]>last for f in result["fills"]))

    def test_double_cost_and_passive(self):
        a=run(self.data); b=run(self.data,Risk(cost_bps=30)); c=run(self.data,benchmark=True)
        self.assertGreater(b["metrics"]["costs"],a["metrics"]["costs"])
        self.assertEqual(a["metrics"]["observations"],c["metrics"]["observations"])

    def test_export(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); export(p,self.data)
            self.assertTrue(all((p/n).is_file() for n in ["summary.json","trades.csv","equity.csv","index.html"]))
            self.assertIn("Synthetic data only",(p/"index.html").read_text())

if __name__ == "__main__":
    unittest.main()
