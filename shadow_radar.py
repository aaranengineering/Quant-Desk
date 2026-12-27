"""Read-only, delayed market radar and prospective observational shadow book.

No broker orders. Rejected models are observations only, not approved signals.
Capture once after the actual NY session; never backfill a missed forward date.
"""
import argparse
import json
import math
import statistics
from datetime import datetime,date,timedelta,timezone
from pathlib import Path

from active_stock_lab import SYMBOLS as STOCKS,select,trade
from intraday_lab import NY,SYMBOLS as ETFS,TRIALS,expected,stamp,hash_payload,trade_index
from historical import reader
from paper_credentials import credentials
from research_lab import private_write

START="2026-12-28"
SYMBOLS=ETFS+STOCKS
OUT=Path("historical-output/shadow")
CALENDAR="https://paper-api.alpaca.markets/v2/calendar"
BARS="https://data.alpaca.markets/v2/stocks/bars"

def session_end(row):
    return datetime.fromisoformat(row["date"]+"T"+row["close"]).replace(tzinfo=NY)

def collect(get,now,target,rehearsal=False):
    today=now.astimezone(NY).date().isoformat()
    if not rehearsal and (target!=today or target<START):
        raise ValueError("Forward observations can only be captured on their scheduled session date")
    lo=(date.fromisoformat(target)-timedelta(days=45)).isoformat()
    rows=get(CALENDAR,{"start":lo,"end":target,"date_type":"TRADING"})
    dates=[x["date"] for x in rows]
    if dates!=sorted(set(dates)) or any(not lo<=d<=target for d in dates):
        raise ValueError("Invalid calendar")
    if not dates or dates[-1]!=target:
        return {"status":"MARKET CLOSED","session":target,"approved_models":0,"orders":0}
    if now<session_end(rows[-1])+timedelta(minutes=30):
        return {"status":"WAIT FOR COMPLETED DELAYED SESSION","session":target,"approved_models":0,"orders":0}
    if len(rows)<15:raise ValueError("Missing lookback sessions")
    rows=rows[-15:]; days=[x["date"] for x in rows]
    ix={r["date"]:expected(r) for r in rows}
    values={n:{d:{} for d in days} for n in SYMBOLS}
    start=datetime.fromisoformat(days[0]+"T00:00").replace(tzinfo=NY)
    end=session_end(rows[-1])
    params={"symbols":",".join(SYMBOLS),"timeframe":"30Min","start":start.isoformat(),
            "end":end.isoformat(),"feed":"sip","adjustment":"all","limit":10000,"sort":"asc"}
    tokens=set()
    for _ in range(100):
        response=get(BARS,params)
        for n,bars in response["bars"].items():
            if n not in values:raise ValueError("Unexpected instrument")
            for b in bars:
                t=stamp(b["t"]); d=t.date().isoformat(); k=t.isoformat()
                if d not in ix or k not in ix[d]:continue
                if k in values[n][d]:raise ValueError("Duplicate bar")
                v=[float(b[x]) for x in ("o","h","l","c","v")]
                if any(not math.isfinite(x) or x<=0 for x in v) or not(v[2]<=min(v[0],v[3])<=max(v[0],v[3])<=v[1]):
                    raise ValueError("Invalid OHLCV")
                values[n][d][k]=v
        token=response.get("next_page_token")
        if not token:break
        if token in tokens:raise ValueError("Repeated pagination token")
        tokens.add(token);params={**params,"page_token":token}
    else:raise ValueError("Pagination cap")
    for n,series in values.items():
        for d in days:
            if set(series[d])!=set(ix[d]):raise ValueError(f"Incomplete regular-session bars: {n} {d}")
    data={n:{d:[values[n][d][k] for k in ix[d]] for d in days} for n in SYMBOLS}
    return summarize(data,days,now,rehearsal)

def summarize(data,days,now,rehearsal):
    d,prev=days[-1],days[-2]
    radar={}
    for n in SYMBOLS:
        b=data[n][d]
        radar[n]={"close_to_close_pct":100*(b[-1][3]/data[n][prev][-1][3]-1),
                  "opening_relative_volume":b[0][4]/statistics.mean(data[n][p][0][4] for p in days[:-1]),
                  "session_range_pct":100*(max(x[1] for x in b)/min(x[2] for x in b)-1)}
    simulations={}
    for t in TRIALS+("relative_volume_orb",):
        fills=[]
        names=select(data,days,len(days)-1,True) if t=="relative_volume_orb" else ETFS
        for n in names:
            bars=data[n][d]
            if t=="relative_volume_orb":prices=trade(bars)
            else:
                j=trade_index(t,bars,data[n][prev][-1][3])
                prices=(bars[j][0],bars[-1][3]) if j is not None else None
            if not prices:continue
            buy,sell=prices
            fills.append({"symbol":n,"gross_bps":10000*(sell/buy-1),
                          "net_bps_estimate":10000*(sell*.9995/(buy*1.0005)-1),
                          "double_cost_bps_estimate":10000*(sell*.999/(buy*1.001)-1)})
        simulations[t]={"status":"REJECTED MODEL; OBSERVATION ONLY","fills":fills}
    return {"status":"REHEARSAL (historical)" if rehearsal else "FORWARD OBSERVATION",
            "session":d,"captured_at_utc":now.astimezone(timezone.utc).isoformat(),
            "data_sha256":hash_payload(data),"feed":"delayed SIP","radar":radar,
            "shadow_model_observations":simulations,"approved_models":0,"orders":0,
            "limitations":"Completed-bar hypothetical estimates only, not live signals or broker fills; no performance approval."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rehearsal",metavar="YYYY-MM-DD",help="Historical data path check; never counted as prospective")
    args=p.parse_args()
    now=datetime.now(timezone.utc)
    target=args.rehearsal or now.astimezone(NY).date().isoformat()
    date.fromisoformat(target)
    out=OUT/("rehearsal.json" if args.rehearsal else f"{target}.json")
    if not args.rehearsal and out.exists():
        old=json.loads(out.read_text())
        if old.get("session")!=target or old.get("status")!="FORWARD OBSERVATION":raise ValueError("Invalid existing observation")
        print("Already captured",target,"; no duplicate.")
        return
    result=collect(reader(*credentials()),now,target,bool(args.rehearsal))
    if result["status"] in ("FORWARD OBSERVATION","REHEARSAL (historical)"):
        private_write(out,result)
    print(json.dumps({"status":result["status"],"session":target,
          "instruments":len(result.get("radar",{})),"orders":0,
          "observational_fills":sum(len(x["fills"]) for x in result.get("shadow_model_observations",{}).values())},indent=2))

if __name__=="__main__":
    main()
