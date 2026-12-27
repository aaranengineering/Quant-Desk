import unittest
from datetime import datetime,timezone
from shadow_radar import collect,summarize,SYMBOLS

class ShadowTests(unittest.TestCase):
    def test_backfill_rejected_before_provider(self):
        with self.assertRaisesRegex(ValueError,"scheduled session"):
            collect(lambda *a: self.fail("provider called"),datetime(2026,12,29,22,tzinfo=timezone.utc),"2026-12-28")
    def test_market_closed(self):
        self.assertEqual(collect(lambda *a: [],datetime(2026,12,27,22,tzinfo=timezone.utc),"2026-12-27",True)["status"],"MARKET CLOSED")
    def test_not_ready(self):
        r={"date":"2026-12-28","open":"09:30","close":"16:00"}
        self.assertEqual(collect(lambda *a:[r],datetime(2026,12,28,20,tzinfo=timezone.utc),"2026-12-28")["status"],"WAIT FOR COMPLETED DELAYED SESSION")
    def test_rehearsal_observation_only(self):
        days=[f"2026-12-{i:02d}" for i in range(1,16)]
        data={n:{d:[[100,102,99,101,1e6] for _ in range(13)] for d in days} for n in SYMBOLS}
        r=summarize(data,days,datetime(2026,12,27,22,tzinfo=timezone.utc),True)
        self.assertEqual(r["status"],"REHEARSAL (historical)")
        self.assertEqual(r["orders"],0)
        self.assertEqual(r["approved_models"],0)
        self.assertEqual(len(r["radar"]),9)
        self.assertTrue(all("REJECTED" in x["status"] for x in r["shadow_model_observations"].values()))
