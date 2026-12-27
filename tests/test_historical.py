import unittest
from quantdesk import synthetic
from historical import fetch, fetch_available, research, ProviderError, CoverageError

class HistoricalTests(unittest.TestCase):
    def fake(self, missing=False):
        def get(endpoint,params):
            if endpoint.endswith("/calendar"):
                return [{"date":"2024-01-02"},{"date":"2024-01-03"}]
            if not params.get("page_token"):
                return {"bars":{"SPY":[{"t":"2024-01-02T05:00:00Z","o":100,"c":101}]},
                        "next_page_token":"next"}
            bars=[{"t":"2024-01-03T05:00:00Z","o":101,"c":102}]
            return {"bars":{"SPY":bars if not missing else []},"next_page_token":None}
        return get

    def test_pagination_and_calendar(self):
        d=fetch(self.fake(),symbols=("SPY",),start="2024-01-02",end="2024-01-03")
        self.assertEqual(len(d["SPY"]),2)

    def test_missing_session_fails(self):
        with self.assertRaises(ValueError):
            fetch(self.fake(True),symbols=("SPY",),start="2024-01-02",end="2024-01-03")

    def test_consolidated_history_default(self):
        def get(endpoint,params):
            if endpoint.endswith("/stocks/bars"):
                self.assertEqual(params["feed"],"sip")
            return self.fake()(endpoint,params)
        data,feed,failures=fetch_available(get,symbols=("SPY",),start="2024-01-02",end="2024-01-03")
        self.assertEqual(feed,"sip")
        self.assertEqual(failures,[])

    def test_free_feed_fallback_only_on_coverage_or_entitlement(self):
        def get(endpoint,params):
            if endpoint.endswith("/stocks/bars") and params["feed"]=="sip":
                raise ProviderError(403,endpoint)
            return self.fake()(endpoint,params)
        data,feed,failures=fetch_available(get,symbols=("SPY",),start="2024-01-02",end="2024-01-03")
        self.assertEqual(feed,"iex")
        self.assertEqual(len(failures),1)

    def test_calendar_mismatch_diagnostic(self):
        with self.assertRaisesRegex(CoverageError,"missing 1"):
            fetch(self.fake(True),symbols=("SPY",),start="2024-01-02",end="2024-01-03")

    def test_holdout_boundary(self):
        d=synthetic()
        d["SPY"]=d.pop("SIM_A")
        dates=[b.session for b in d["SPY"]]
        r=research(d,holdout=dates[220])
        self.assertEqual(r["holdout_first_session"],dates[220])
        self.assertEqual(r["holdout"]["strategy"]["observations"],len(dates)-220)
        self.assertEqual(r["holdout"]["SPY_buy_hold"]["observations"],len(dates)-220)

if __name__=="__main__":
    unittest.main()
