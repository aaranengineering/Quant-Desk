"""Short-duration, high-relative-volume stock breakout research (long-only)."""
import json
import math
import statistics
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import date,timedelta
from pathlib import Path
import threading
import time

from historical import reader
from paper_credentials import credentials
from research_lab import private_write
from intraday_lab import expected,stamp,hash_payload

# Fixed small surviving-stock research sample, not paper's 7,000-stock PIT universe.
SYMBOLS=("AAPL","MSFT","JPM","XOM","WMT","JNJ")
START="2019-12-02"
END="2021-12-31"
CACHE=Path(".research-cache/active-stock-chunks")
OUT=Path("historical-output/active-stock-lab.json")
SOURCE="https://www.abarbon.com/papers/a-profitable-day-trading-strategy-for-the-u-s-equity-market"
MAX_PER_SYMBOL=.25
MAX_EXPOSURE=.75
# Simplified 30-minute variant of relative-volume ORB. Not direct replication
# (paper uses 5-minute ranges, long/short stocks, leverage and broad universes).
RELATIVE_VOLUME=2.0
LOOKBACK=14

def fetch_chunk(get,n,indexes):
    lo,hi=min(indexes),max(indexes)
    path=CACHE/f"{n}-{lo}-{hi}.json"
    if path.is_file():
        obj=json.loads(path.read_text())
        d=obj["sessions"]
        if set(d)!=set(indexes) or hash_payload(d)!=obj["sha256"] or any(len(d[k])!=len(indexes[k]) for k in indexes):
            raise ValueError("Invalid active-stock cache chunk")
        return d
    d={s:{} for s in indexes}
    params={"symbols":n,"timeframe":"30Min","start":lo+"T00:00:00-05:00",
            "end":(date.fromisoformat(hi)+timedelta(days=1)).isoformat()+"T00:00:00-05:00",
            "adjustment":"all","feed":"sip","limit":10000,"sort":"asc"}
    seen=set()
    for page in range(500):
        r=get("https://data.alpaca.markets/v2/stocks/bars",params)
        for sym,bars in r["bars"].items():
            if sym!=n:raise ValueError("Unexpected symbol")
            for b in bars:
                t=stamp(b["t"]);s=t.date().isoformat();k=t.isoformat()
                if s in indexes and k in indexes[s]:
                    if k in d[s]:raise ValueError("Duplicate bar")
                    v=[float(b[x]) for x in ("o","h","l","c","v")]
                    if any(not math.isfinite(x) or x<=0 for x in v) or not(v[2]<=min(v[0],v[3])<=max(v[0],v[3])<=v[1]):
                        raise ValueError("Invalid OHLCV")
                    d[s][k]=v
        token=r.get("next_page_token")
        if not token:break
        if token in seen:raise ValueError("Repeated page")
        seen.add(token);params={**params,"page_token":token}
        if (page+1)%20==0:print(f"{n} {lo[:4]}: {page+1} pages checked",flush=True)
    else:raise ValueError("Pagination cap")
    gaps=[(s,len(d[s]),len(ts)) for s,ts in indexes.items() if set(d[s])!=set(ts)]
    if gaps:raise ValueError(f"Incomplete stock data for {n}: {gaps[:6]}")
    compact={s:[d[s][k] for k in ts] for s,ts in indexes.items()}
    private_write(path,{"sessions":compact,"sha256":hash_payload(compact)})
    print(f"Validated {n} {lo[:4]} {len(compact)} sessions",flush=True)
    return compact

def load():
    pair=credentials()
    raw=reader(*pair)("https://paper-api.alpaca.markets/v2/calendar",{"start":START,"end":END,"date_type":"TRADING"})
    groups={}
    for r in raw: groups.setdefault(r["date"][:4],{})[r["date"]]=expected(r)
    # This records a fixed calendar and bounded batches, no partial chunk saves.
    lock=threading.Lock();next_allowed=[0.]
    def worker(n,y,ix):
        get=reader(*pair)
        def limited(endpoint,params):
            with lock:
                w=next_allowed[0]-time.monotonic()
                if w>0:time.sleep(w)
                next_allowed[0]=time.monotonic()+.45
            return get(endpoint,params)
        return n,y,fetch_chunk(limited,n,ix)
    completed={}
    with ThreadPoolExecutor(max_workers=3) as pool:
        tasks=[pool.submit(worker,n,y,ix) for y,ix in groups.items() for n in SYMBOLS]
        for future in as_completed(tasks):
            n,y,c=future.result();completed[n,y]=c
    return {n:{d:b for y in sorted(groups) for d,b in completed[n,y].items()} for n in SYMBOLS}

def select(data,days,i,filtered):
    d=days[i]; scored=[]
    if i<LOOKBACK:return []
    for n in SYMBOLS:
        b=data[n][d]
        prev=[data[n][p] for p in days[i-LOOKBACK:i]]
        if len(b)!=13 or b[0][3]<=b[0][0]:continue
        if b[0][0]<=5 or statistics.mean(sum(x[4] for x in bars) for bars in prev)<1_000_000:
            continue
        ratio=b[0][4]/statistics.mean(bars[0][4] for bars in prev)
        if not filtered or ratio>=RELATIVE_VOLUME:
            scored.append((ratio,n))
    return [n for _,n in sorted(scored,key=lambda t:(-t[0],t[1]))[:3]]

def trade(bars):
    if len(bars)!=13 or bars[0][3]<=bars[0][0]:return None
    high,stop=bars[0][1],bars[0][2]
    for j in range(1,12):
        if bars[j][3]>high:
            i=j+1
            entry=bars[i][0]
            if entry<=stop:return None
            for b in bars[i:]:
                # Once bought at open, a low touching stop implies exit;
                # for a gap through it, conservatively use the lower open.
                if b[2]<=stop:
                    return entry,min(b[0],stop)
            return entry,bars[-1][3]
    return None

def simulate(data,lo,hi,filtered,fee_bps):
    days=sorted(data[SYMBOLS[0]])
    if days[-1]>END or any(sorted(data[n])!=days for n in SYMBOLS):raise ValueError("Coverage invalid")
    value=peak=1000.; maxdd=0.; returns=[]; trades=[]; halt=False
    for i,d in enumerate(days):
        if not lo<=d<=hi or i<LOOKBACK or any(len(data[n][d])!=13 for n in SYMBOLS):continue
        start=value;net=0.
        if not halt:
            names=select(data,days,i,filtered)
            for n in names:
                fill=trade(data[n][d])
                if fill is None:continue
                buy,sell=fill
                ret=sell/buy-1
                adjusted=sell*(1-fee_bps/1e4)/(buy*(1+fee_bps/1e4))-1
                net+=start*MAX_PER_SYMBOL*adjusted
                trades.append((ret,adjusted))
        value+=net;returns.append(value/start-1)
        peak=max(peak,value);dd=1-value/peak;maxdd=max(maxdd,dd)
        if dd>=.15:halt=True
    vol=statistics.stdev(returns) if len(returns)>1 else 0
    return {"return_pct":100*(value/1000-1),"day_end_max_drawdown_pct":100*maxdd,
       "sharpe_zero_rate":statistics.mean(returns)/vol*math.sqrt(252) if vol else None,
       "trades":len(trades),"risk_halted":halt,"days":len(returns),
       "mean_gross_bps":statistics.mean(x[0] for x in trades)*1e4 if trades else None,
       "mean_net_bps":statistics.mean(x[1] for x in trades)*1e4 if trades else None,
       "net_win_rate_pct":100*sum(x[1]>0 for x in trades)/len(trades) if trades else None}

if __name__=="__main__":
    data=load();windows=[]
    for lo,hi in (("2020-01-02","2020-12-31"),("2021-01-01","2021-12-31")):
        a=simulate(data,lo,hi,True,5);b=simulate(data,lo,hi,True,10);c=simulate(data,lo,hi,False,5)
        passed=bool(not a["risk_halted"] and not b["risk_halted"] and b["return_pct"]>0 and
                    a["sharpe_zero_rate"] is not None and c["sharpe_zero_rate"] is not None and
                    a["sharpe_zero_rate"]>c["sharpe_zero_rate"] and a["trades"]>=30)
        windows.append({"start":lo,"end":hi,"relative_volume_orb":a,"double_cost":b,"unfiltered_matched_orb":c,"screen_pass":passed})
    report={"classification":"Development-only 30-minute long-only proxy; not paper replication or approval.",
       "source":SOURCE,"data_sha256":hash_payload(data),"fixed_universe":SYMBOLS,
       "windows":windows,"all_windows_screen_pass":all(w["screen_pass"] for w in windows),
       "limitations":["Only six retrospectively selected large caps; paper used thousands, smaller stocks, 5-minute bars and leverage.",
                      "5bps per side proxy, 10bps stress; stop fills modeled conservatively but not guaranteed.",
                      "Day-end drawdown not intraday risk; no real trades or fresh holdout."]}
    private_write(OUT,report);print(json.dumps(report,indent=2))
