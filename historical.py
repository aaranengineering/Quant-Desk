"""Read-only historical research input. Only GET calls to Alpaca data/paper calendar."""
import argparse
import getpass
import hashlib
import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, HTTPRedirectHandler, build_opener
from urllib.error import HTTPError
from zoneinfo import ZoneInfo
from quantdesk import Bar, Risk, run, validate, HYPOTHESIS

# Fixed before seeing results. Research only; not recommendations or orders.
SYMBOLS = ("SPY", "QQQ", "IWM", "DIA", "EFA", "TLT")
START = "2017-01-03"
HOLDOUT = "2022-01-03"
END = "2025-12-31"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("Unexpected HTTP redirect; aborted")

def reader(key, secret):
    opener=build_opener(NoRedirect())
    def get(endpoint, params):
        if endpoint not in ("https://paper-api.alpaca.markets/v2/calendar",
                            "https://data.alpaca.markets/v2/stocks/bars"):
            raise ValueError("Endpoint denied")
        request=Request(endpoint+"?"+urlencode(params),method="GET",
                        headers={"APCA-API-KEY-ID":key,"APCA-API-SECRET-KEY":secret,
                                 "Accept":"application/json"})
        try:
            with opener.open(request,timeout=30) as response:
                return json.load(response)
        except HTTPError as error:
            raise RuntimeError(f"Provider refused read-only request (HTTP {error.code})") from None
    return get

def fetch(get, symbols=SYMBOLS, start=START, end=END, feed="iex"):
    if date.fromisoformat(end)>=date.today() or date.fromisoformat(start)>date.fromisoformat(end):
        raise ValueError("Use completed historical dates")
    calendar=get("https://paper-api.alpaca.markets/v2/calendar", {"start":start,"end":end})
    sessions=[x["date"] for x in calendar]
    if not sessions or sessions!=sorted(set(sessions)):
        raise ValueError("Invalid market calendar")
    data={s:[] for s in symbols}
    eastern=ZoneInfo("America/New_York")
    params={"symbols":",".join(symbols),"timeframe":"1Day","start":start+"T00:00:00-05:00",
            "end":(date.fromisoformat(end)+timedelta(days=1)).isoformat()+"T00:00:00-05:00",
            "limit":10000,"adjustment":"all","feed":feed,"sort":"asc"}
    # Start/end are fixed in winter; filter dates strictly to requested calendar.
    seen=set()
    for _ in range(100):
        result=get("https://data.alpaca.markets/v2/stocks/bars",params)
        for sym,bars in result["bars"].items():
            if sym not in data:
                raise ValueError("Unexpected symbol")
            for b in bars:
                ts=datetime.fromisoformat(b["t"].replace("Z","+00:00"))
                session=ts.astimezone(eastern).date().isoformat()
                if start<=session<=end:
                    data[sym].append(Bar(session,float(b["o"]),float(b["c"])))
        token=result.get("next_page_token")
        if not token:
            break
        if token in seen:
            raise ValueError("Repeated pagination token")
        seen.add(token)
        params={**params,"page_token":token}
    else:
        raise ValueError("Pagination limit reached")
    for sym in data:
        if [b.session for b in data[sym]]!=sessions:
            raise ValueError(f"Calendar coverage mismatch for {sym}")
    validate(data)
    return data

def research(data, holdout=HOLDOUT, lookback=HYPOTHESIS["lookback"]):
    dates=[b.session for b in next(iter(data.values()))]
    ix=next((i for i,s in enumerate(dates) if s>=holdout),None)
    if ix is None or ix<=lookback+1:
        raise ValueError("Not enough pre-holdout warmup")
    development={n:bars[:ix] for n,bars in data.items()}
    untouched={n:bars[ix-lookback-1:] for n,bars in data.items()}
    def evaluate(period):
        return {name:r["metrics"] for name,r in {
            "strategy":run(period,lookback=lookback),
            "double_cost":run(period,Risk(cost_bps=30),lookback=lookback),
            "equal_weight_buy_hold":run(period,lookback=lookback,benchmark=True),
            "SPY_buy_hold":run({"SPY":period["SPY"]},lookback=lookback,benchmark=True),
        }.items()}
    return {"development":evaluate(development),"holdout":evaluate(untouched),
            "holdout_first_session":dates[ix],"holdout_end":dates[-1],
            "warnings":["Adjusted prices approximate total return; not executable fills.",
                        "Fixed surviving ETF universe may introduce selection bias.",
                        "USD results do not include GBP conversion, tax or all fees.",
                        "Historical data is not independent live paper evidence.",
                        "Do not tune on the holdout; preserve all trials."]}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",default="historical-output")
    parser.add_argument("--feed",choices=("iex","sip"),default="iex")
    args=parser.parse_args()
    key=os.environ.get("ALPACA_PAPER_KEY") or getpass.getpass("Paper-only key ID: ")
    secret=os.environ.get("ALPACA_PAPER_SECRET") or getpass.getpass("Paper-only secret: ")
    if not key or not secret:
        raise SystemExit("Paper-only keys required; no request sent.")
    data=fetch(reader(key,secret),feed=args.feed)
    raw={n:[dat.__dict__ for dat in bars] for n,bars in data.items()}
    encoded=json.dumps(raw,sort_keys=True,separators=(",",":")).encode()
    out=Path(args.output); out.mkdir(parents=True,exist_ok=True)
    results=research(data)
    results["data_fingerprint_sha256"]=hashlib.sha256(encoded).hexdigest()
    results["provenance"]={"provider":"Alpaca","feed":args.feed,"adjustment":"all",
                           "start":START,"end":END,"symbols":list(SYMBOLS)}
    results["hypothesis"]=HYPOTHESIS
    # No raw licensed data is published or committed.
    (out/"research.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
    print(json.dumps(results,indent=2))

if __name__=="__main__":
    main()
