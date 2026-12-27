"""Price shock event study; not an earnings-event backtest."""
import math
import statistics
import json
from pathlib import Path
from quantdesk import run, Risk, validate
from research_lab import CACHE, load_data, private_write, END

WARMUP=63
HOLD=5
THRESHOLD=2.0
TRIALS={
 "overnight-shock-reversal-v4":"Long after a negative overnight gap <= -2 trailing 20-session daily-return standard deviations. Hold at most 5 sessions; next open only.",
 "overnight-shock-continuation-v4":"Long after a positive overnight gap >= 2 trailing 20-session daily-return standard deviations. Hold at most 5 sessions; next open only."
}
# Fixed before seeing results. This proxy studies overnight shocks, not necessarily
# earnings, and is not a replication of short-term equity reversal literature.
SOURCES=("https://mba.tuck.dartmouth.edu/pages/faculty/Ken.french/Data_Library/det_10_port_form_pr_1_0.html",
         "https://www.philadelphiafed.org/-/media/frbp/assets/working-papers/2021/wp21-07.pdf")

def event_score(bars,j):
    if j<21:
        return 0.
    prev=j-1
    ret=[bars[k].close/bars[k-1].close-1 for k in range(j-20,j)]
    vol=max(statistics.stdev(ret),.002)
    return (bars[j].open/bars[prev].close-1)/vol

def weights(identifier,data,index,risk):
    sign=-1 if identifier=="overnight-shock-reversal-v4" else 1
    if identifier not in TRIALS:
        raise ValueError("Unknown candidate")
    scores=[]
    # Only completed days available; find most recent qualifying event per asset.
    for n,bars in data.items():
        for j in range(index,max(index-HOLD,-1),-1):
            strength=sign*event_score(bars,j)
            if strength>=THRESHOLD:
                scores.append((strength,n))
                break
    names=[n for _,n in sorted(scores,key=lambda t:(-t[0],t[1]))[:3]]
    return {n:min(risk.max_position,risk.max_invested/len(names)) for n in names} if names else {}

def evaluate(data):
    dates=validate(data)
    if dates[-1].isoformat()>END:
        raise ValueError("Holdout prohibited")
    windows=[]
    for first,last in (("2018-01-02","2019-12-31"),("2020-01-02","2021-12-31")):
        indexes=[i for i,d in enumerate(dates) if first<=d.isoformat()<=last]
        ix=max(indexes[0],WARMUP+1)
        sub={n:bars[ix-WARMUP-1:indexes[-1]+1] for n,bars in data.items()}
        base=run(sub,lookback=WARMUP,benchmark=True,benchmark_weight=.75)["metrics"]
        candidates={}
        for identifier in TRIALS:
            fn=lambda d,i,r:weights(identifier,d,i,r)
            a=run(sub,lookback=WARMUP,cadence=1,signal_fn=fn)["metrics"]
            b=run(sub,Risk(cost_bps=30),lookback=WARMUP,cadence=1,signal_fn=fn)["metrics"]
            screen=bool(not a["risk_halted"] and not b["risk_halted"] and b["return_pct"]>0
                and a["illustrative_sharpe"] is not None and base["illustrative_sharpe"] is not None
                and a["illustrative_sharpe"]>base["illustrative_sharpe"]
                and a["max_drawdown_pct"]<base["max_drawdown_pct"])
            candidates[identifier]={"base":a,"double_cost":b,"screen_pass":screen}
        windows.append({"start":dates[ix].isoformat(),"end":dates[indexes[-1]].isoformat(),
                        "passive_75pct":base,"candidates":candidates})
    return {"classification":"Development-only price shock proxy, not earnings data; no approval.",
            "registered_trials":TRIALS,"sources":SOURCES,"windows":windows,
            "all_windows_screen_pass":{n:all(w["candidates"][n]["screen_pass"] for w in windows) for n in TRIALS}}

def main():
    if not CACHE.is_file():
        raise SystemExit("Development cache needed; no requests sent")
    data,feed,sha=load_data()
    results=evaluate(data)
    results.update({"feed":feed,"data_sha256":sha})
    private_write(Path("historical-output/shock-lab.json"),results)
    for w in results["windows"]:
        print(w["start"],w["end"])
        for n,r in w["candidates"].items():
            m=r["base"]
            print(n,"return",round(m["return_pct"],2),"drawdown",round(m["max_drawdown_pct"],2),
                 "Sharpe",None if m["illustrative_sharpe"] is None else round(m["illustrative_sharpe"],2),
                 "cost stress return",round(r["double_cost"]["return_pct"],2),"screen",r["screen_pass"])
    print(results["all_windows_screen_pass"])

if __name__=="__main__":
    main()
