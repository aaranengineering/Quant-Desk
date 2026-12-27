"""Offline synthetic portfolio replay. No network, real assets, or broker calls."""
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
import argparse
import csv
import html
import json
import math
import random
import statistics

@dataclass(frozen=True)
class Bar:
    session: str
    open: float
    close: float

@dataclass(frozen=True)
class Risk:
    initial_cash: float = 1000.0
    max_position: float = .25
    max_invested: float = .75
    max_drawdown: float = .15
    cost_bps: float = 15.0

HYPOTHESIS = {
    "id": "momentum-v1", "lookback": 63, "rebalance_sessions": 21,
    "rule": "hold up to three positive 63-session momentum assets, equally weighted",
    "evidence": "synthetic functional test only",
    "source": "https://www.aqr.com/Insights/Research/Journal-Article/Time-Series-Momentum",
}

def synthetic(seed=42, sessions=420):
    rng = random.Random(seed)
    names = ("SIM_A", "SIM_B", "SIM_C", "SIM_D", "SIM_E")
    values = {n: [] for n in names}
    last = dict.fromkeys(names, 100.0)
    day = date(2024, 1, 2)
    while len(values[names[0]]) < sessions:
        if day.weekday() < 5:
            j = len(values[names[0]])
            regime = .0007 if j < 155 or j >= 255 else -.002
            market = rng.gauss(regime, .008)
            for k,n in enumerate(names):
                op = last[n] * math.exp(rng.gauss(0, .002))
                cl = op * math.exp(market + (k-2)*.00016 + rng.gauss(0,.006))
                values[n].append(Bar(day.isoformat(),op,cl))
                last[n] = cl
        day += timedelta(days=1)
    return values

def validate(data):
    if not data:
        raise ValueError("No data")
    dates = None
    for name,bars in sorted(data.items()):
        if not bars:
            raise ValueError("Missing bars: "+name)
        parsed = [date.fromisoformat(b.session) for b in bars]
        if any(a >= b for a,b in zip(parsed, parsed[1:])):
            raise ValueError("Duplicate or unordered sessions")
        if any((b-a).days > 4 for a,b in zip(parsed,parsed[1:])):
            raise ValueError("Stale or missing sessions")
        for b in bars:
            if any(not math.isfinite(v) or v <= 0 for v in (b.open,b.close)):
                raise ValueError("Invalid price")
        if dates is not None and parsed != dates:
            raise ValueError("Mismatched session coverage")
        dates = parsed
    return dates

def targets(data, previous, lookback, risk):
    if previous < lookback:
        return {}
    scored = []
    for n,bars in data.items():
        ret = bars[previous].close / bars[previous-lookback].close - 1
        if ret > 0:
            scored.append((ret,n))
    names = [n for _,n in sorted(scored,key=lambda t:(-t[0],t[1]))[:3]]
    if not names:
        return {}
    weight = min(risk.max_position,risk.max_invested/len(names))
    return {n:weight for n in names}

def run(data, risk=Risk(), lookback=63, cadence=21, benchmark=False,
        signal_fn=None, benchmark_weight=1.0):
    dates = validate(data)
    if not (0 < risk.initial_cash and 0 < risk.max_position <= 1 and
            0 < risk.max_invested <= 1 and 0 < risk.max_drawdown < 1 and
            0 <= risk.cost_bps <= 1000 and lookback >= 1 and cadence >= 1 and
            0 <= benchmark_weight <= 1):
        raise ValueError("Invalid configuration")
    if len(dates) <= lookback+1:
        raise ValueError("Insufficient history")
    names = sorted(data)
    pos = dict.fromkeys(names,0.0)
    cash, peak = risk.initial_cash, risk.initial_cash
    halt=False
    fills, equity=[],[]
    cost = risk.cost_bps/10000
    for i in range(lookback+1,len(dates)):
        prices = {n:data[n][i].open for n in names}
        prev = i-1
        open_value = cash+sum(pos[n]*prices[n] for n in names)
        if not benchmark and open_value <= peak*(1-risk.max_drawdown):
            halt=True
        rebalance = (i-lookback-1)%cadence == 0
        if halt or (benchmark and i==lookback+1) or (not benchmark and rebalance):
            w = {} if halt else ({n:benchmark_weight/len(names) for n in names} if benchmark else
                    (signal_fn(data,prev,risk) if signal_fn else targets(data,prev,lookback,risk)))
            if (any(n not in pos or not math.isfinite(v) or v<0 for n,v in w.items())
                or sum(w.values()) > (1.0 if benchmark else risk.max_invested) + 1e-9
                or (not benchmark and any(v>risk.max_position+1e-9 for v in w.values()))):
                raise RuntimeError("Signal exceeds portfolio risk limits")
            desired = {n:open_value*w.get(n,0)/prices[n] for n in names}
            # Sells first; buying is cash constrained including expenses.
            for n in names:
                qty=max(0,pos[n]-desired[n])
                if qty>1e-10:
                    amount=qty*prices[n]; fee=amount*cost
                    pos[n]-=qty; cash+=amount-fee
                    fills.append(dict(session=dates[i].isoformat(),signal_session=dates[prev].isoformat(),
                                      asset=n,side="SELL",quantity=qty,price=prices[n],cost=fee))
            for n in names:
                qty=min(max(0,desired[n]-pos[n]), max(0,cash)/(prices[n]*(1+cost)))
                if qty>1e-10:
                    amount=qty*prices[n]; fee=amount*cost
                    pos[n]+=qty; cash-=amount+fee
                    fills.append(dict(session=dates[i].isoformat(),signal_session=dates[prev].isoformat(),
                                      asset=n,side="BUY",quantity=qty,price=prices[n],cost=fee))
            if cash < -1e-7 or any(q < -1e-10 for q in pos.values()):
                raise RuntimeError("Risk invariant violated")
        close_value=cash+sum(pos[n]*data[n][i].close for n in names)
        peak=max(peak,close_value)
        dd=1-close_value/peak
        if not benchmark and dd>=risk.max_drawdown:
            halt=True  # actual exit earliest next simulated open
        equity.append(dict(session=dates[i].isoformat(),equity=close_value,cash=cash,
                           drawdown=dd,halted=halt,positions=sum(q>1e-10 for q in pos.values())))
    rets=[b["equity"]/a["equity"]-1 for a,b in zip(equity,equity[1:])]
    vol=statistics.stdev(rets)*math.sqrt(252) if len(rets)>1 else 0
    sharpe=statistics.mean(rets)*252/vol if vol else None
    return {"equity":equity,"fills":fills,"metrics":{
        "initial":risk.initial_cash,"final":equity[-1]["equity"],
        "return_pct":100*(equity[-1]["equity"]/risk.initial_cash-1),
        "max_drawdown_pct":100*max(p["drawdown"] for p in equity),
        "costs":sum(f["cost"] for f in fills),"transactions":len(fills),
        "annualized_volatility_pct":100*vol,"illustrative_sharpe":sharpe,
        "risk_halted":halt,"observations":len(equity)}}

def write_csv(path,rows,fields):
    with path.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)

def export(out,data):
    out.mkdir(parents=True,exist_ok=True)
    result=run(data)
    stressed=run(data,Risk(cost_bps=30))
    passive=run(data,benchmark=True)
    metrics={"base":result["metrics"],"double_cost":stressed["metrics"],"passive":passive["metrics"]}
    (out/"summary.json").write_text(json.dumps({"data":"SYNTHETIC / NOT INVESTMENT EVIDENCE",
        "hypothesis":HYPOTHESIS,"metrics":metrics},indent=2),encoding="utf-8")
    fields=["session","signal_session","asset","side","quantity","price","cost"]
    write_csv(out/"trades.csv",result["fills"],fields)
    write_csv(out/"equity.csv",result["equity"],
              ["session","equity","cash","drawdown","halted","positions"])
    labels=[("Base replay",result),("Double costs",stressed),("Passive comparator",passive)]
    table="".join(f"<tr><td>{html.escape(n)}</td><td>${r['metrics']['final']:.2f}</td>"
        f"<td>{r['metrics']['return_pct']:.2f}%</td><td>{r['metrics']['max_drawdown_pct']:.2f}%</td>"
        f"<td>${r['metrics']['costs']:.2f}</td><td>{r['metrics']['transactions']}</td></tr>" for n,r in labels)
    allvals=[pt["equity"] for _,r in labels for pt in r["equity"]]
    lo=min(allvals)*.99; hi=max(allvals)*1.01
    def line(r):
        rows=r["equity"]
        return " ".join(f"{50+900*i/max(1,len(rows)-1):.1f},{230-190*(x['equity']-lo)/(hi-lo):.1f}" for i,x in enumerate(rows))
    colors=["#60e6aa","#f8b65f","#9faeff"]
    svg="".join(f'<polyline fill="none" stroke="{color}" stroke-width="2.5" points="{line(r)}"/>' for color,(_,r) in zip(colors, labels))
    legend=" · ".join(f'<span style="color:{c}">{n}</span>' for c,(n,_) in zip(colors,labels))
    (out/"index.html").write_text(f"""<!doctype html><html lang="en"><meta charset=utf-8>
<meta name=viewport content="width=device-width, initial-scale=1">
<title>Aaran's Quant Desk | Sandbox</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#101620;color:#e7edf7;font:16px system-ui;line-height:1.5}}
main{{max-width:1100px;margin:auto;padding:32px 20px}}h1{{font-size:clamp(28px,5vw,44px);margin:0}}
small{{color:#aebed0}}section{{background:#1a2332;border:1px solid #344357;padding:20px;margin:18px 0;border-radius:14px}}
.warn{{background:#352b1d;border-color:#8b6c32;color:#ffe0a3}}table{{border-collapse:collapse;width:100%;min-width:580px}}
td,th{{text-align:left;padding:12px 8px;border-bottom:1px solid #344357}}.scroll{{overflow:auto}}
a{{color:#a9d2ff}}svg{{width:100%;height:auto}}.badge{{color:#61e6aa;font-weight:bold}} </style><main>
<small>RESEARCH DESK &nbsp; / &nbsp; PHASE 01</small><h1>Aaran's Quant Desk</h1>
<p class=badge>OFFLINE · PAPER ONLY · NO BROKER CONNECTION</p>
<section class=warn><strong>Synthetic data only.</strong> All amounts are fictional USD. Results test mechanics, not market profitability. No actual trades or money.</section>
<section><h2>Replay equity</h2><p>{legend}</p><svg viewBox="0 0 1000 260" role="img" aria-label="Synthetic portfolio equity plot"><line x1="50" y1="230" x2="950" y2="230" stroke="#64748b"/><text x="50" y="20" fill="#aebed0">${hi:.0f}</text><text x="50" y="250" fill="#aebed0">${lo:.0f}</text>{svg}</svg></section>
<section><h2>Results and cost sensitivity</h2><div class=scroll><table><thead><tr><th>Run</th><th>Final (USD)</th><th>Return</th><th>Drawdown</th><th>Costs</th><th>Fills</th></tr></thead><tbody>{table}</tbody></table></div>
<p>Hypothesis: positive 63-session momentum, rebalance every 21 sessions; up to 3 holdings. 25% target position cap / 75% target allocation. Drawdown halt at 15%, exit next simulated open.</p></section>
<section><h2>Research gate</h2><p>Functional simulation only. Historical evidence, held-out results, live paper data and fill reconciliation are pending.</p><p><a href="trades.csv">Trade ledger</a> · <a href="equity.csv">Daily equity</a> · <a href="summary.json">Summary and hypothesis</a></p></section></main></html>""",encoding="utf-8")
    return metrics

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",default="report")
    args=parser.parse_args()
    m=export(Path(args.output),synthetic())
    print("SYNTHETIC REPLAY — no market evidence or real money")
    print(json.dumps(m,indent=2))

if __name__=="__main__":
    main()
