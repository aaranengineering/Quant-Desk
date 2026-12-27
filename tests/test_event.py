import unittest
from event_lab import classify,dedup,study,fetch_news
from quantdesk import Bar,synthetic

def article(h="Apple Q1 EPS beats estimates",t="2019-01-03T22:15:00Z",ident=1,symbols=None):
    return {"id":ident,"headline":h,"symbols":symbols or ["AAPL"],"created_at":t,"updated_at":t,
            "source":"fixture","url":"https://example.com/"}

class EventTests(unittest.TestCase):
    def test_explicit_beat_and_miss(self):
        self.assertEqual(classify(article())["direction"],"beat")
        self.assertEqual(classify(article("Apple Q1 EPS misses consensus estimates"))["direction"],"miss")

    def test_ambiguity_and_preview(self):
        self.assertIsNone(classify(article("Apple to report Q1 EPS, may beat estimates")))
        self.assertIsNone(classify(article("Apple Q1 revenue beats estimates")))
        self.assertIsNone(classify(article(symbols=["AAPL","MSFT"])))
        self.assertIsNone(classify(article("Microsoft Q1 EPS beats estimates")))

    def test_conservative_timestamp(self):
        a=article();a["updated_at"]="2019-01-04T15:00:00Z"
        self.assertEqual(classify(a)["available_at"],"2019-01-04T15:00:00+00:00")
        a["updated_at"]="2019-01-06T00:00:00Z"
        self.assertIsNone(classify(a))

    def test_dedup_no_future_choice(self):
        a=classify(article())
        b=classify(article("Apple Q1 EPS misses estimates","2019-01-04T15:00:00Z",2))
        self.assertEqual(dedup([b,a]),[a])

    def test_next_session(self):
        dates=[b.session for b in synthetic(sessions=100)["SIM_A"]]
        # Use 2019 dates to meet frozen evaluation scope.
        from datetime import date,timedelta
        start=date(2019,1,2); sessions=[]
        while len(sessions)<50:
            if start.weekday()<5:sessions.append(start.isoformat())
            start+=timedelta(days=1)
        bar=[Bar(s,100+i,100+i) for i,s in enumerate(sessions)]
        market=[Bar(s,100,100) for s in sessions]
        r=study({"AAPL":bar,"SPY":market},[classify(article())])[0]
        self.assertGreater(r["entry_session"],"2019-01-03")
        self.assertEqual(r["exit_session"],sessions[sessions.index(r["entry_session"])+20])

    def test_paginated_news(self):
        def mock(endpoint,params):
            self.assertEqual(params["include_content"],"false")
            if "page_token" not in params:
                return {"news":[article()],"next_page_token":"p"}
            return {"news":[article(ident=2)],"next_page_token":None}
        data=fetch_news(mock,"AAPL",2019,pause=0)
        self.assertEqual(data["article_count"],2)

if __name__=="__main__":
    unittest.main()
