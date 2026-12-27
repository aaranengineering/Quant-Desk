"""Development-only earnings-headline event study. No broker orders."""
import argparse
import bisect
import getpass
import hashlib
import json
import math
import os
import re
import statistics
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from quantdesk import Bar, validate
from historical import fetch_available, reader
from research_lab import private_write, digest

# Fixed research sample of known large intermediaries, not an unbiased PIT universe.
# Current survivors selected retrospectively; never claim stock-universe alpha.
NAMES={"AAPL":r"\bapple\b","MSFT":r"\bmicrosoft\b","JPM":r"\b(?:jpmorgan|jp morgan|j\.p\. morgan)\b",
       "XOM":r"\bexxon(?: mobil)?\b","WMT":r"\bwal[- ]?mart\b","JNJ":r"\bjohnson\s*(?:&|and)\s*johnson\b"}
PRICE_SYMBOLS=tuple(NAMES)+("SPY",)
START="2019-01-02"
END="2021-12-31"
HOLD=20
NEWS_URL="https://data.alpaca.markets/v1beta1/news"
CACHE_ROOT=Path(".research-cache/earnings")
PRICE_CACHE=CACHE_ROOT/"prices.json"
OUTPUT=Path("historical-output/event-lab.json")
NY=ZoneInfo("America/New_York")
POS=r"\b(?:beat(?:s|en)?|top(?:s|ped)?|exceed(?:s|ed)?)\b"
NEG=r"\b(?:miss(?:es|ed)?|fall(?:s|en)? short of)\b"
EXPECTED=r"\b(?:estimates?|expectations?|consensus)\b"
EPS=r"\b(?:eps|earnings per share)\b"
QUARTER=r"\b(?:q[1-4]|first|second|third|fourth|quarterly|quarter)\b"
PREVIEW=r"\b(?:preview|will report|to report|could|may|forecast to|expected to|not beat|fails to beat)\b"

def parse_datetime(value):
    dt=datetime.fromisoformat(value.replace("Z","+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Missing time zone")
    return dt

def classify(article):
    # Require exactly one tagged ticker and company named, explicit quarter/EPS,
    # explicit direction vs estimate; reject ambiguity and future previews.
    symbols=list(dict.fromkeys(article.get("symbols",[])))
    if len(symbols)!=1 or symbols[0] not in NAMES:
        return None
    n=symbols[0]
    h=article["headline"].lower()
    if not re.search(NAMES[n],h) or not re.search(QUARTER,h) or re.search(PREVIEW,h):
        return None
    def matches(direction):
        return (re.search(EPS+r".{0,60}"+direction+r".{0,50}"+EXPECTED,h)
                or re.search(direction+r".{0,45}"+EPS+r".{0,30}"+EXPECTED,h))
    pos,neg=bool(matches(POS)),bool(matches(NEG))
    if pos==neg:
        return None
    t=max(parse_datetime(article["created_at"]),parse_datetime(article["updated_at"]))
    # Conservatively treat latest update as publication time of the stored wording,
    # and discard articles whose last update is >24h after creation.
    if t-parse_datetime(article["created_at"])>timedelta(days=1):
        return None
    return {"id":int(article["id"]),"ticker":n,"available_at":t.isoformat(),
            "direction":"beat" if pos else "miss","source":article.get("source",""),
            "headline":article["headline"],"url":article.get("url")}

def fetch_news(get,ticker,year,pause=.35):
    start=f"{year}-01-01T00:00:00Z"
    end=f"{year}-12-31T23:59:59Z"
    params={"symbols":ticker,"start":start,"end":end,"sort":"asc",
            "limit":50,"include_content":"false","exclude_contentless":"false"}
    events=[]; article_ids=set(); seen_pages=set(); article_count=0; timestamps=[]
    for index in range(500):  # 25k rows per ticker-year. Fail rather than silently truncate.
        page=get(NEWS_URL,params)
        for a in page["news"]:
            if a["id"] in article_ids:
                continue
            article_ids.add(a["id"]); article_count+=1
            timestamps.append(parse_datetime(a["created_at"]).isoformat())
            e=classify(a)
            if e is not None and e["ticker"]==ticker and start[:4]==parse_datetime(e["available_at"]).astimezone(NY).strftime("%Y"):
                events.append(e)
        token=page.get("next_page_token")
        if not token:
            break
        if token in seen_pages:
            raise ValueError("Repeated news pagination token")
        seen_pages.add(token); params={**params,"page_token":token}
        if pause:
            time.sleep(pause)
    else:
        raise ValueError("News pagination ceiling; no partial results saved")
    if article_count==0:
        raise ValueError(f"No news coverage for {ticker} {year}; data not valid for test")
    return {"ticker":ticker,"year":year,"article_count":article_count,
            "first_created_at":min(timestamps),"last_created_at":max(timestamps),
            "events":events}

def dedup(events):
    # First qualifying article per symbol, followed by a 20-day blackout.
    # Do not retroactively select better-looking news.
    out=[]; last={}
    for e in sorted(events,key=lambda e:(parse_datetime(e["available_at"]),e["id"])):
        t=parse_datetime(e["available_at"]); n=e["ticker"]
        if n in last and t-last[n]<timedelta(days=20):
            continue
        last[n]=t; out.append(e)
    return out

def study(data,events):
    dates=[d.isoformat() for d in validate(data)]
    result=[]
    for e in dedup(events):
        n=e["ticker"]
        if n not in data or n=="SPY":
            continue
        available=parse_datetime(e["available_at"]).astimezone(NY).date().isoformat()
        # Always next trading calendar date, including after-hours/weekends.
        i=bisect.bisect_right(dates,available)
        j=i+HOLD
        if available<START or available>END or j>=len(dates):
            continue
        if dates[i]>END or dates[j]>END:
            continue
        r=data[n][j].open/data[n][i].open-1
        market=data["SPY"][j].open/data["SPY"][i].open-1
        # 15bps per side, 30bps stress each side; rough total costs.
        result.append({"ticker":n,"direction":e["direction"],"id":e["id"],
                       "available_at":e["available_at"],"entry_session":dates[i],"exit_session":dates[j],
                       "return_pct":100*r,"market_return_pct":100*market,
                       "excess_after_cost_pct":100*(r-market-.003),
                       "excess_after_double_cost_pct":100*(r-market-.006)})
    return result

def summarize(events):
    report={}
    for name,lo,hi in (("2019_2020","2019-01-01","2020-12-31"),("2021","2021-01-01","2021-12-31")):
        report[name]={}
        for direction in ("beat","miss"):
            # Exclude positions crossing evaluation window; no reused exit.
            selected=[e for e in events if lo<=e["entry_session"]<=hi and e["exit_session"]<=hi and e["direction"]==direction]
            v=[e["excess_after_cost_pct"] for e in selected]
            stress=[e["excess_after_double_cost_pct"] for e in selected]
            report[name][direction]={"observations":len(v),"mean_excess_after_cost_pct":statistics.mean(v) if v else None,
                "median_excess_after_cost_pct":statistics.median(v) if v else None,
                "positive_excess_pct":100*sum(x>0 for x in v)/len(v) if v else None,
                "stress_mean_pct":statistics.mean(stress) if stress else None}
    return report

def load_or_fetch(get):
    if PRICE_CACHE.is_file():
        payload=json.loads(PRICE_CACHE.read_text())
        data={s:[Bar(**b) for b in bars] for s,bars in payload["bars"].items()}
        if set(data)!=set(PRICE_SYMBOLS) or digest(data)[1]!=payload["sha256"]:
            raise ValueError("Corrupt price cache")
        dates=validate(data)
        if dates[0].isoformat()!=START or dates[-1].isoformat()!=END:
            raise ValueError("Price cache range mismatch")
    else:
        data,feed,_=fetch_available(get,symbols=PRICE_SYMBOLS,start=START,end=END)
        raw,sha=digest(data)
        payload={"feed":feed,"sha256":sha,"bars":raw}
        private_write(PRICE_CACHE,payload)
    chunks=[]
    for n in NAMES:
        for y in (2019,2020,2021):
            path=CACHE_ROOT/f"{n}-{y}.json"
            if path.is_file():
                chunk=json.loads(path.read_text())
                if chunk["ticker"]!=n or chunk["year"]!=y or chunk["article_count"]<=0:
                    raise ValueError("Invalid cached news chunk")
            else:
                if get is None:
                    raise ValueError("Incomplete cache; credentials are necessary for first download")
                print(f"Fetching historical headlines {n} {y}...",flush=True)
                chunk=fetch_news(get,n,y)
                private_write(path,chunk)
            chunks.append(chunk)
    return data,payload,chunks

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    args=parser.parse_args()
    complete=PRICE_CACHE.is_file() and all((CACHE_ROOT/f"{n}-{y}.json").is_file() for n in NAMES for y in (2019,2020,2021))
    get=None
    if not complete:
        key=os.environ.get("ALPACA_PAPER_KEY") or getpass.getpass("Paper-only key ID: ")
        secret=os.environ.get("ALPACA_PAPER_SECRET") or getpass.getpass("Paper-only secret: ")
        if not key or not secret:
            raise SystemExit("No credentials provided; no download")
        get=reader(key,secret)
    data,payload,chunks=load_or_fetch(get)
    all_events=[e for chunk in chunks for e in chunk["events"]]
    rows=study(data,all_events)
    report={"classification":"Development event study, news headline proxy, no executable portfolio, no fresh holdout",
            "price_feed":payload["feed"],"price_sha256":payload["sha256"],"fixed_universe":list(NAMES),
            "news_coverage":[{k:v for k,v in ch.items() if k!="events"}|{"matched_headlines":len(ch["events"])} for ch in chunks],
            "source":"https://docs.alpaca.markets/us/docs/historical-news-data",
            "academic_context":"https://www.philadelphiafed.org/-/media/frbp/assets/working-papers/2021/wp21-07.pdf",
            "summary":summarize(rows),"events":rows,
            "warnings":["Retrospective surviving stock sample, possible headline classification error.",
                        "Event returns overlap across stocks; not additive portfolio profits.",
                        "Article latest update used conservatively; no claim of actual surprise data.",
                        "20-session open-to-open prices approximate fills; taxes and FX excluded.",
                        "No trade approval: audit matched headlines and sample coverage; prospective validation required."]}
    private_write(OUTPUT,report)
    print(json.dumps({"classification":report["classification"],"summary":report["summary"],
                      "events":len(rows)},indent=2))
    print("Saved private event report:",OUTPUT)

if __name__=="__main__":
    main()
