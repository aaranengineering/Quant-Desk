"""Descriptive issuer-reported earnings growth event pilot (not analyst surprise)."""
import bisect
import json
import statistics
from pathlib import Path
from quantdesk import Bar,validate
from research_lab import digest,private_write
from event_lab import PRICE_CACHE

FACTS=Path(".research-cache/issuer-earnings.json")
OUT=Path("historical-output/issuer-earnings-pilot.json")
HOLD=20
GROWTH=20.0

def evaluate(data,facts,hold=HOLD):
    if hold not in (3,20):
        raise ValueError('Only the preregistered 3- and 20-session horizons are supported')
    dates=[d.isoformat() for d in validate(data)]
    rows=[]
    for r in facts:
        if r["growth_pct"] is None:
            continue
        # No same day activation; no reliance on exact press release clock time.
        i=bisect.bisect_right(dates,r["release_date"])
        j=i+hold
        if i>=len(dates) or j>=len(dates):
            continue
        if dates[i]<"2019-01-02" or dates[j]>"2021-12-31" or r["ticker"] not in data:
            raise ValueError("Outside fixed research scope")
        ticker=r["ticker"]
        rr=data[ticker][j].open/data[ticker][i].open-1
        bm=data["SPY"][j].open/data["SPY"][i].open-1
        rows.append({**r,"category":"high_growth" if r["growth_pct"]>=GROWTH else "other",
              "entry":dates[i],"exit":dates[j],"return_pct":100*rr,"market_return_pct":100*bm,
              "excess_after_cost_pct":100*(rr-bm-.003),
              "excess_after_double_cost_pct":100*(rr-bm-.006)})
    def stats(rows):
        values=[r["excess_after_cost_pct"] for r in rows]
        stress=[r["excess_after_double_cost_pct"] for r in rows]
        return {"events":len(rows),"mean_excess_pct":statistics.mean(values) if values else None,
               "median_excess_pct":statistics.median(values) if values else None,
               "stress_excess_pct":statistics.mean(stress) if stress else None,
               "positive_excess_rate":sum(v>0 for v in values)/len(values) if values else None}
    results={}
    for name,lo,hi in (("2019_2020","2019-01-01","2020-12-31"),("2021","2021-01-01","2021-12-31")):
        results[name]={k:stats([r for r in rows if lo<=r["entry"] and r["exit"]<=hi and r["category"]==k])
                       for k in ("high_growth","other")}
    return {"classification":"Descriptive company release pilot, not actual earnings surprise or independent validation.",
         "fixed_rule":f"GAAP diluted quarterly EPS grew >=20% year-over-year; compare to other releases; next session open, {hold}-session horizon.",
         "sample":"Three longstanding US mega-caps, retrospectively selected; 2019–2021.",
         "summary":results,"rows":rows,
         "warnings":["GAAP EPS growth can reflect buybacks, one-off taxes, base effects or reserve releases; not analyst surprise.",
                     "Small overlapping event sample, sector and pandemic distribution confound; not a tradable portfolio.",
                     "SPY comparison is not a sector or beta match. 30bps estimated roundtrip, doubled cost stress.",
                     "No paper strategy approval. Need more representative event data and fresh prospective evaluation."]}

if __name__=="__main__":
    p=json.loads(PRICE_CACHE.read_text())
    data={n:[Bar(**b) for b in bars] for n,bars in p["bars"].items()}
    if digest(data)[1]!=p["sha256"]:
        raise SystemExit("Price integrity check failed")
    facts=json.loads(FACTS.read_text())
    report=evaluate(data,facts)
    private_write(OUT,report)
    print(json.dumps({"classification":report["classification"],"summary":report["summary"],
                      "events":len(report["rows"])},indent=2))
