"""Development-only trials; never re-tunes the 2022–25 inspected holdout."""
import argparse
import getpass
import hashlib
import json
import math
import os
from pathlib import Path
from datetime import datetime, timezone
import statistics

from historical import fetch_available, reader, SYMBOLS, START
from quantdesk import Bar, Risk, validate, run

END="2021-12-31"
CACHE=Path(".research-cache/development.json")
OUTPUT=Path("historical-output/development-lab.json")
WARMUP=252

# Preregistered before accessing development results for these new hypotheses.
# AQR publishes 12-month momentum studies (different universe/constraints).
# Moreira/Muir study volatility-managed factors (not this exact rule).
TRIALS=(
    {"id":"trend-12m-v2","rule":"Equal-weight positive 252-session trends, up to 3; monthly-ish",
     "source":"https://www.aqr.com/Insights/Research/Journal-Article/Time-Series-Momentum"},
    {"id":"sma-10m-v2","rule":"Equal-weight assets above 210-session moving average; rank distance, up to 3",
     "source":"https://papers.ssrn.com/sol3/papers.cfm?abstract_id=962461"},
    {"id":"trend-vol-v2","rule":"12-month positive trend, inverse recent volatility, 25% per asset cap",
     "source":"https://www.nber.org/papers/w22208"}
)

def compute_weights(trial_id,data,i,risk):
    score=[]
    for name,bars in data.items():
        series=[b.close for b in bars[:i+1]]
        if trial_id=="sma-10m-v2":
            x=series[-1]/statistics.mean(series[-210:])-1
        else:
            x=series[-1]/series[-253]-1
        if x>0:
            score.append((x,name))
    names=[n for _,n in sorted(score,key=lambda t:(-t[0],t[1]))[:3]]
    if not names:
        return {}
    if trial_id!="trend-vol-v2":
        return {n:min(risk.max_position,risk.max_invested/len(names)) for n in names}
    vol_weights={}
    for name in names:
        recent=[b.close for b in data[name][i-20:i+1]]
        vol=statistics.stdev(math.log(b/a) for a,b in zip(recent,recent[1:]))
        vol_weights[name]=1/max(vol,.002)
    total=sum(vol_weights.values())
    return {n:min(risk.max_position,risk.max_invested*v/total) for n,v in vol_weights.items()}

def digest(data):
    raw={n:[b.__dict__ for b in bars] for n,bars in data.items()}
    return raw,hashlib.sha256(json.dumps(raw,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def private_write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    tmp=path.with_suffix(".tmp")
    # Preserve old baseline report; this only writes dedicated cache/lab outputs.
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    try:
        with os.fdopen(fd,"w") as f:
            json.dump(value,f,indent=2)
        os.chmod(tmp,0o600)
        os.replace(tmp,path)
    finally:
        if tmp.exists():
            tmp.unlink()

def load_data(refresh=False):
    if CACHE.is_file() and not refresh:
        payload=json.loads(CACHE.read_text())
        data={n:[Bar(**b) for b in bars] for n,bars in payload["bars"].items()}
        if set(data)!=set(SYMBOLS) or digest(data)[1]!=payload["sha256"]:
            raise ValueError("Invalid cache integrity")
        dates=validate(data)
        if dates[0].isoformat()!=START or dates[-1].isoformat()!=END:
            raise ValueError("Wrong cached development data range")
        return data,payload["feed"],payload["sha256"]
    key=os.environ.get("ALPACA_PAPER_KEY") or getpass.getpass("Paper-only key ID: ")
    secret=os.environ.get("ALPACA_PAPER_SECRET") or getpass.getpass("Paper-only secret: ")
    if not key or not secret:
        raise ValueError("Paper credentials required")
    data,feed,_=fetch_available(reader(key,secret),start=START,end=END)
    raw,sha=digest(data)
    private_write(CACHE,{"feed":feed,"sha256":sha,"bars":raw})
    return data,feed,sha

def evaluate(data):
    dates=validate(data)
    if dates[-1].isoformat()>END:
        raise ValueError("Holdout data prohibited in development lab")
    windows=[]
    # Fixed contiguous evaluation windows with identical preceding warmup.
    # Each window is restarted, so no cross-window account state.
    for first,last in (("2018-01-02","2019-12-31"),("2020-01-02","2021-12-31")):
        valid=[i for i,d in enumerate(dates) if first<=d.isoformat()<=last]
        ix=max(valid[0],WARMUP+1) if valid else len(dates)
        if not valid or ix>valid[-1]:
            continue
        sub={n:bars[ix-WARMUP-1:valid[-1]+1] for n,bars in data.items()}
        def metrics(res):
            return res["metrics"]
        candidates={}
        for trial in TRIALS:
            ident=trial["id"]
            fn=lambda d,i,r:compute_weights(ident,d,i,r)
            a=metrics(run(sub,lookback=WARMUP,signal_fn=fn))
            stress=metrics(run(sub,Risk(cost_bps=30),lookback=WARMUP,signal_fn=fn))
            candidates[ident]={"base":a,"double_cost":stress}
        comp=metrics(run(sub,lookback=WARMUP,benchmark=True,benchmark_weight=.75))
        spy=metrics(run({"SPY":sub["SPY"]},lookback=WARMUP,benchmark=True,benchmark_weight=.75))
        for ident,stats in candidates.items():
            # Conservative screening only; a passing window is not a strategy approval.
            x,y=stats["base"],stats["double_cost"]
            stats["screen_pass"]=bool(not x["risk_halted"] and not y["risk_halted"]
                and y["return_pct"]>0 and x["illustrative_sharpe"] is not None
                and comp["illustrative_sharpe"] is not None
                and x["illustrative_sharpe"]>comp["illustrative_sharpe"]
                and x["max_drawdown_pct"]<comp["max_drawdown_pct"])
        windows.append({"start":dates[ix].isoformat(),"end":dates[valid[-1]].isoformat(),
                        "passive_75pct":comp,"spy_75pct":spy,"candidates":candidates})
    if len(windows)!=2:
        raise ValueError("Development windows missing")
    screens={t["id"]:all(w["candidates"][t["id"]]["screen_pass"] for w in windows) for t in TRIALS}
    return {"classification":"DEVELOPMENT ONLY. No fresh holdout / no approval.",
            "trial_count":len(TRIALS),
            "registered_trials":TRIALS,
            "windows":windows,"all_windows_screen_pass":screens,
            "next_gate":"Independent robustness testing and fresh forward paper validation; no live orders."}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh",action="store_true",help="Fetch development data again (prompts for credentials)")
    args=parser.parse_args()
    data,feed,sha=load_data(args.refresh)
    result=evaluate(data)
    result.update({"feed":feed,"data_sha256":sha,"timestamp_utc":datetime.now(timezone.utc).isoformat()})
    private_write(OUTPUT,result)
    print(json.dumps({"classification":result["classification"],"windows":result["windows"],
        "all_windows_screen_pass":result["all_windows_screen_pass"]},indent=2))
    print("Saved private report:",OUTPUT)

if __name__=="__main__":
    main()
