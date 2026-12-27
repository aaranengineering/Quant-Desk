"""Development-only 30-minute intraday simulation, no live or paper orders."""
import hashlib
import json
import math
import statistics
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from historical import reader, ProviderError
from paper_credentials import credentials
from research_lab import private_write

NY=ZoneInfo("America/New_York")
SYMBOLS=("SPY","QQQ","IWM")
START="2018-12-31"
END="2021-12-31"
CACHE=Path(".research-cache/intraday-30min.json")
OUT=Path("historical-output/intraday-lab.json")
CHUNKS=Path(".research-cache/intraday-chunks")
TRIALS=("last_half_hour","opening_range_breakout")
SOURCES={"last_half_hour":"https://doi.org/10.1016/j.jfineco.2018.05.009",
         "opening_range_breakout":"https://doi.org/10.1016/j.frl.2012.09.001"}
# Fixed before downloading/observing intraday returns.
MAX_PER_SYMBOL=.25
MAX_DRAWDOWN=.15

def hash_payload(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def stamp(t):
    return datetime.fromisoformat(t.replace("Z","+00:00")).astimezone(NY)

def expected(calendar_row):
    d=calendar_row["date"]
    o=datetime.fromisoformat(d+"T"+calendar_row["open"]).replace(tzinfo=NY)
    c=datetime.fromisoformat(d+"T"+calendar_row["close"]).replace(tzinfo=NY)
    times=[]
    while o<c:
        times.append(o.isoformat()); o+=timedelta(minutes=30)
    if o!=c:
        raise ValueError("Calendar session not divisible into 30-minute bars")
    return times

def fetch_chunk(get,n,indexes,lo,hi):
    path=CHUNKS/f"{n}-{lo}-{hi}.json"
    if path.is_file():
        obj=json.loads(path.read_text())
        compact=obj["sessions"]
        if hash_payload(compact)!=obj["sha256"] or set(compact)!=set(indexes) or any(len(compact[d])!=len(indexes[d]) for d in indexes):
            raise ValueError("Invalid existing intraday chunk")
        return compact
    data={d:{} for d in indexes}
    params={"symbols":n,"timeframe":"30Min","start":lo+"T00:00:00-05:00",
            "end":(date.fromisoformat(hi)+timedelta(days=1)).isoformat()+"T00:00:00-05:00",
            "limit":10000,"adjustment":"all","feed":"sip","sort":"asc"}
    seen=set()
    for p in range(500):
        res=get("https://data.alpaca.markets/v2/stocks/bars",params)
        for symbol,bars in res["bars"].items():
            if symbol!=n:
                raise ValueError("Unexpected ticker")
            for b in bars:
                dt=stamp(b["t"]); d=dt.date().isoformat(); k=dt.isoformat()
                if d in indexes and k in indexes[d]:
                    if k in data[d]:
                        raise ValueError("Duplicate regular-session bar")
                    values=[float(b[x]) for x in ("o","h","l","c")]
                    if any(not math.isfinite(v) or v<=0 for v in values) or not(values[2]<=min(values[0],values[3])<=max(values[0],values[3])<=values[1]):
                        raise ValueError("Invalid OHLC")
                    data[d][k]=values
        token=res.get("next_page_token")
        if not token:
            break
        if token in seen:
            raise ValueError("Duplicate page token")
        seen.add(token);params={**params,"page_token":token}
        if (p+1)%15==0:
            print(f"{n} {lo[:4]}: {p+1} pages checked",flush=True)
    else:
        raise ValueError("Incomplete history: chunk pagination cap")
    problems=[(d,len(data[d]),len(ts)) for d,ts in indexes.items() if set(data[d])!=set(ts)]
    if problems:
        raise ValueError(f"Incomplete regular-session data, {n}: {problems[:8]}")
    compact={d:[data[d][k] for k in ts] for d,ts in indexes.items()}
    private_write(path,{"sessions":compact,"sha256":hash_payload(compact)})
    print(f"Validated chunk {n} {lo[:4]}: {len(compact)} sessions",flush=True)
    return compact

def fetch(pair):
    get=reader(*pair)
    calendar=get("https://paper-api.alpaca.markets/v2/calendar",{"start":START,"end":END,"date_type":"TRADING"})
    indexes={r["date"]:expected(r) for r in calendar}
    if not indexes or list(indexes)!=sorted(indexes):
        raise ValueError("Invalid market calendar")
    groups={}
    for d,ts in indexes.items():
        groups.setdefault(d[:4],{})[d]=ts
    jobs=[(n,year,ix,min(ix),max(ix)) for year,ix in groups.items() for n in SYMBOLS]
    lock=threading.Lock()
    next_allowed=[0.]
    def worker(job):
        n,year,ix,lo,hi=job
        get_local=reader(*pair)
        def limited(endpoint,params):
            with lock:
                wait=next_allowed[0]-time.monotonic()
                if wait>0:time.sleep(wait)
                next_allowed[0]=time.monotonic()+.45 # <134 starts/min aggregate
            return get_local(endpoint,params)
        return n,year,fetch_chunk(limited,n,ix,lo,hi)
    completed={}
    with ThreadPoolExecutor(max_workers=3) as pool:
        tasks=[pool.submit(worker,job) for job in jobs]
        for future in as_completed(tasks):
            n,year,chunk=future.result();completed[n,year]=chunk
    return {n:{d:bars for year in sorted(groups) for d,bars in completed[n,year].items()} for n in SYMBOLS}

def load():
    if CACHE.is_file():
        obj=json.loads(CACHE.read_text())
        if hash_payload(obj["data"])!=obj["sha256"]:
            raise ValueError("Cache integrity")
        return obj["data"],obj["sha256"]
    print("Downloading consolidated 30-minute bars for three liquid ETF research proxies...",flush=True)
    data=fetch(credentials())
    sha=hash_payload(data)
    private_write(CACHE,{"data":data,"sha256":sha,"feed":"sip","period":[START,END]})
    return data,sha

def trade_index(trial,bars,previous_close):
    # Exclude early-close sessions from active and comparator runs.
    if len(bars)!=13:
        return None
    if trial=="last_half_hour":
        return 12 if bars[0][3]>previous_close else None
    if trial=="opening_range_breakout":
        first_high=bars[0][1]
        # Confirmation on a completed bar; entry at next bar's open.
        for i in range(1,12):
            if bars[i][3]>first_high:
                return i+1
        return None
    if trial=="always_last_half_hour":
        return 12
    if trial=="always_after_range":
        return 1
    raise ValueError("Unknown trial")

def simulate(data,trial,lo,hi,fee_bps):
    days=sorted(data[SYMBOLS[0]])
    value=peak=1000.;max_dd=0.;rets=[];trades=[];halt=False
    for i,d in enumerate(days):
        if i==0 or not lo<=d<=hi:
            continue
        prior=days[i-1]
        if any(len(data[n][d])!=13 for n in SYMBOLS):
            continue
        pnl=0.; start=value
        if not halt:
            for n in SYMBOLS:
                bars=data[n][d]
                pclose=data[n][prior][-1][3]
                j=trade_index(trial,bars,pclose)
                if j is None:
                    continue
                buy=bars[j][0]; sell=bars[-1][3]
                # Preplanned regular close exit approximated by final bar close.
                # 5bps/side and higher stress include spread/slippage/fees proxy.
                gross=sell/buy-1
                net=(sell*(1-fee_bps/10000))/(buy*(1+fee_bps/10000))-1
                pnl+=start*MAX_PER_SYMBOL*net
                trades.append({"session":d,"symbol":n,"entry_bar":j,"gross_bps":gross*10000,"net_bps":net*10000})
        value+=pnl;peak=max(peak,value);dd=1-value/peak;max_dd=max(max_dd,dd)
        if dd>=MAX_DRAWDOWN and trial in TRIALS:
            halt=True
        rets.append(value/start-1)
    vol=statistics.stdev(rets) if len(rets)>1 else 0
    return {"final":value,"return_pct":100*(value/1000-1),"day_end_max_drawdown_pct":100*max_dd,
            "zero_rate_sharpe":statistics.mean(rets)/vol*math.sqrt(252) if vol else None,
            "trades":len(trades),"eligible_days":len(rets),"risk_halted":halt,
            "mean_gross_trade_bps":statistics.mean(t["gross_bps"] for t in trades) if trades else None,
            "mean_net_trade_bps":statistics.mean(t["net_bps"] for t in trades) if trades else None,
            "net_win_rate_pct":100*sum(t["net_bps"]>0 for t in trades)/len(trades) if trades else None}

def evaluate(data):
    days=sorted(data[SYMBOLS[0]])
    if days[-1]>END or any(sorted(data[n])!=days for n in SYMBOLS):
        raise ValueError("Invalid data range/sessions")
    out=[]
    for lo,hi in (("2019-01-02","2020-12-31"),("2021-01-01","2021-12-31")):
        trials={}
        for t in TRIALS:
            benchmark="always_last_half_hour" if t=="last_half_hour" else "always_after_range"
            a=simulate(data,t,lo,hi,5)
            b=simulate(data,t,lo,hi,10)
            comp=simulate(data,benchmark,lo,hi,5)
            passed=bool(not a["risk_halted"] and not b["risk_halted"] and b["return_pct"]>0
                       and a["zero_rate_sharpe"] is not None and comp["zero_rate_sharpe"] is not None
                       and a["zero_rate_sharpe"]>comp["zero_rate_sharpe"])
            trials[t]={"base":a,"double_cost":b,"unconditional_benchmark":comp,"screen_pass":passed}
        out.append({"start":lo,"end":hi,"trials":trials})
    return {"classification":"Development only, bar-close approximations; no strategy approval.",
            "sources":SOURCES,"windows":out,
            "all_windows_screen_pass":{t:all(w["trials"][t]["screen_pass"] for w in out) for t in TRIALS},
            "limitations":["30-minute bars, not quotes or executable fills. Day-end drawdown misses intraday loss.",
                           "Long-only, 25% per symbol & 75% maximum notional; 15% day-end trading halt.",
                           "5bps per side estimate; 10bps stress. No leverage, no taxes or FX.",
                           "Highly correlated ETF proxy sample; no strategy tuning or fresh forward evidence."]}

if __name__=="__main__":
    data,sha=load(); report=evaluate(data);report["data_sha256"]=sha
    private_write(OUT,report)
    print(json.dumps(report,indent=2))
