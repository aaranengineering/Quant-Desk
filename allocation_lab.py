"""Two fixed allocation alternatives; development-only, with no order access."""
import json
import math
import statistics
from datetime import datetime, timezone
from pathlib import Path

from quantdesk import Risk, run, validate
from research_lab import load_data, private_write, CACHE, END, WARMUP

TRIALS = (
    {"id":"vol-target-equal-v3","rule":"All six assets equal weighted, monthly-ish, scale allocation down to 8% annualized volatility using trailing 42 sessions, no leverage",
     "source":"https://www.nber.org/papers/w22208"},
    {"id":"inverse-vol-v3","rule":"All six assets, inverse 63-session realized volatility, monthly-ish, 75% total and 25% cap, no leverage",
     "source":"https://www.aqr.com/Insights/Research/White-Papers/Risk-Parity-Risk-Management-and-the-Real-World"},
)

def daily_returns(bars,index,days):
    return [bars[j].close/bars[j-1].close-1 for j in range(index-days+1,index+1)]

def weights(identifier,data,index,risk):
    names=sorted(data)
    if identifier=="vol-target-equal-v3":
        series=[daily_returns(data[n],index,42) for n in names]
        pooled=[statistics.mean(x) for x in zip(*series)]
        vol=max(statistics.stdev(pooled)*math.sqrt(252),.01)
        allocation=min(risk.max_invested,.08/vol)
        return {n:min(risk.max_position,allocation/len(names)) for n in names}
    if identifier=="inverse-vol-v3":
        inv={n:1/max(statistics.stdev(daily_returns(data[n],index,63)),.002) for n in names}
        total=sum(inv.values())
        return {n:min(risk.max_position,risk.max_invested*w/total) for n,w in inv.items()}
    raise ValueError("Unknown trial")

def corr(a,b):
    ma,mb=statistics.mean(a),statistics.mean(b)
    a=[v-ma for v in a]; b=[v-mb for v in b]
    denom=math.sqrt(sum(v*v for v in a)*sum(v*v for v in b))
    return sum(x*y for x,y in zip(a,b))/denom if denom else None

def evaluate(data):
    dates=validate(data)
    if dates[-1].isoformat()>END:
        raise ValueError("Holdout data prohibited")
    daily={n:daily_returns(bars,len(bars)-1,len(bars)-1) for n,bars in data.items()}
    correlation={n:{m:corr(daily[n],daily[m]) for m in daily} for n in daily}
    windows=[]
    for first,last in (("2018-01-02","2019-12-31"),("2020-01-02","2021-12-31")):
        valid=[i for i,d in enumerate(dates) if first<=d.isoformat()<=last]
        ix=max(valid[0],WARMUP+1)
        sub={n:bars[ix-WARMUP-1:valid[-1]+1] for n,bars in data.items()}
        baseline=run(sub,lookback=WARMUP,benchmark=True,benchmark_weight=.75)["metrics"]
        candidates={}
        for trial in TRIALS:
            fn=lambda d,i,r:weights(trial["id"],d,i,r)
            a=run(sub,lookback=WARMUP,signal_fn=fn)["metrics"]
            b=run(sub,Risk(cost_bps=30),lookback=WARMUP,signal_fn=fn)["metrics"]
            screen=bool(not a["risk_halted"] and not b["risk_halted"] and b["return_pct"]>0
                   and a["illustrative_sharpe"] is not None and baseline["illustrative_sharpe"] is not None
                   and a["illustrative_sharpe"]>baseline["illustrative_sharpe"]
                   and a["max_drawdown_pct"]<baseline["max_drawdown_pct"])
            candidates[trial["id"]]={"base":a,"double_cost":b,"screen_pass":screen}
        windows.append({"start":dates[ix].isoformat(),"end":dates[valid[-1]].isoformat(),
                        "passive_75pct":baseline,"candidates":candidates})
    return {"classification":"DEVELOPMENT ONLY; no approval, not fresh holdout",
       "registered_trials":TRIALS,"windows":windows,"correlation":correlation,
       "all_windows_screen_pass":{t["id"]:all(w["candidates"][t["id"]]["screen_pass"] for w in windows) for t in TRIALS}}

def main():
    if not CACHE.is_file():
        raise SystemExit("Run development lab once to initialize the cache")
    data,feed,sha=load_data()
    out=evaluate(data)
    out.update({"feed":feed,"data_sha256":sha,"time_utc":datetime.now(timezone.utc).isoformat()})
    private_write(Path("historical-output/allocation-lab.json"),out)
    print(json.dumps({"all_windows_screen_pass":out["all_windows_screen_pass"],
        "windows":[{"start":w["start"],"end":w["end"],
        "passive":{k:w["passive_75pct"][k] for k in ("return_pct","max_drawdown_pct","illustrative_sharpe")},
        "candidates":{n:{**{k:v["base"][k] for k in ("return_pct","max_drawdown_pct","illustrative_sharpe","risk_halted")},"stress_return":v["double_cost"]["return_pct"],"pass":v["screen_pass"]} for n,v in w["candidates"].items()}} for w in out["windows"]],
        "equity_correlations":{s:out["correlation"]["SPY"][s] for s in ("QQQ","IWM","DIA","EFA","TLT")}},indent=2))

if __name__=="__main__":
    main()
