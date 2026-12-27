"""Issuer NAV total-return screen; retrospective monthly approximation only."""
import hashlib
import html
import json
import math
import re
import statistics
from datetime import datetime
from pathlib import Path
from research_lab import private_write

ROOT=Path(".research-cache/issuer")
FUNDS={"QUAL":"256101","MTUM":"251614","IVV":"239726","IEF":"239456","IAU":"239561"}
WINDOWS=((201401,201712),(201801,202112),(202201,202512))
# Fixed before reading portfolio outcomes. These are research allocations, not recommendations.
PORTFOLIOS={
 "equity_benchmark_75":{"IVV":.75},
 "quality_proxy_75":{"QUAL":.75},
 "risk_matched_broad":{"IVV":.50,"IEF":.125,"IAU":.125},
 "quality_momentum_diversified":{"QUAL":.25,"MTUM":.25,"IEF":.125,"IAU":.125}
}

def rows(path, sheet):
    txt=path.read_text()
    if "<!DOCTYPE" in txt or "<!ENTITY" in txt:
        raise ValueError("Unexpected external XML declarations")
    match=re.search(r'<ss:Worksheet ss:Name="'+re.escape(sheet)+r'">(.*?)</ss:Worksheet>',txt,re.S)
    if not match:
        raise ValueError("Missing worksheet")
    for raw in re.findall(r"<ss:Row[^>]*>(.*?)</ss:Row>",match.group(1),re.S):
        yield [html.unescape(re.sub(r"<[^>]*>","",x)).strip() for x in re.findall(r"<ss:Cell[^>]*>(.*?)</ss:Cell>",raw,re.S)]

def load(path):
    records={}
    seen_header=False
    for row in rows(path,"Performance"):
        if row==["Month End Date","Monthly Total (NAV) Return"]:
            seen_header=True
            continue
        if not seen_header or len(row)!=2 or row[1]=="--":
            continue
        d=datetime.strptime(row[0],"%b %d, %Y")
        key=d.year*100+d.month
        val=float(row[1])/100
        if key in records or not math.isfinite(val) or val<=-1:
            raise ValueError("Invalid monthly series")
        records[key]=val
    return records

def month_list(lo,hi):
    out=[]
    d=lo
    while d<=hi:
        out.append(d)
        d=(d//100+1)*100+1 if d%100==12 else d+1
    return out

def simulate(data,dates,weights,fee_bps):
    if sum(weights.values())>.750000001 or any(v<0 for v in weights.values()):
        raise ValueError("Long-only exposure cap")
    cash=1000.
    positions={n:0. for n in weights}
    peak=1000.
    dd=0.; previous=1000.
    rets=[]; total_cost=0.
    for i,d in enumerate(dates):
        if i==0 or d%100 in (1,4,7,10):
            nav=cash+sum(positions.values())
            target={n:nav*v for n,v in weights.items()}
            turnover=sum(abs(target[n]-positions[n]) for n in weights)
            fee=turnover*fee_bps/10000
            total_cost+=fee
            positions=target
            cash=nav-sum(positions.values())-fee
            if cash<0:
                raise ValueError("Cash insufficient")
        for n in positions:
            positions[n]*=(1+data[n][d])
        value=cash+sum(positions.values())
        peak=max(peak,value); dd=max(dd,1-value/peak)
        rets.append(value/previous-1); previous=value
    return {"annualized_return_pct":100*((previous/1000)**(12/len(dates))-1),
        "total_return_pct":100*(previous/1000-1),"monthly_max_drawdown_pct":100*dd,
        "illustrative_zero_cash_rate_sharpe":statistics.mean(rets)/statistics.stdev(rets)*math.sqrt(12),
        "final":previous,"cost_usd":total_cost,"months":len(dates)}

def main():
    data={n:load(ROOT/(n+"-download")) for n in FUNDS}
    recovered={}
    # Issuer's August 2014 IAU performance cell is "--". Reconstruct
    # exclusively from its documented July 31 and Aug 29 end NAVs; ensure
    # no ex-dividend entries in August, and verify adjacent September.
    if 201408 not in data["IAU"]:
        historical={r[0]:r[1:] for r in rows(ROOT/"IAU-download","Historical") if len(r)>=3}
        aug=[r for d,r in historical.items() if d.startswith("Aug ") and d.endswith(", 2014")]
        if len(aug)!=21 or any(r[1]!="--" for r in aug):
            raise ValueError("Unable to verify IAU missing month")
        jul=float(historical["Jul 31, 2014"][0])
        aug_end=float(historical["Aug 29, 2014"][0])
        sep=float(historical["Sep 30, 2014"][0])
        if abs((sep/aug_end-1)-data["IAU"][201409])>.001:
            raise ValueError("Adjacent issuer NAV discrepancy")
        data["IAU"][201408]=aug_end/jul-1
        recovered["IAU-201408"]={"july_31_nav":jul,"august_29_nav":aug_end,
            "observations":len(aug),"ex_dividends":0,"derived_return":data["IAU"][201408]}
    windows=[]
    for lo,hi in WINDOWS:
        dates=month_list(lo,hi)
        if any(d not in series for d in dates for series in data.values()):
            raise ValueError("Incomplete monthly data: no results")
        m={n:{"base":simulate(data,dates,w,15),"double_cost":simulate(data,dates,w,30)} for n,w in PORTFOLIOS.items()}
        windows.append({"start":lo,"end":hi,"portfolios":m})
    report={"classification":"Retrospective issuer NAV approximations; no fresh holdout, trades, or approval.",
       "sources":{n:{"portfolio_id":i,"sha256":hashlib.sha256((ROOT/(n+"-download")).read_bytes()).hexdigest()} for n,i in FUNDS.items()},
       "warnings":["Fund expenses included in issuer monthly returns; brokerage costs modeled.",
                   "Monthly NAV marks and quarter-boundary fills approximate execution; no intramonth risk or actual fills.",
                   "0% cash yield for all; USD no FX or taxes.",
                   "Quality-only and broad benchmarks intentionally exceed per-instrument active risk cap; not trade proposals.",
                   "Prior drawdown stop cannot be simulated reliably at monthly frequency. No candidate approval."],
       "fixed_allocations":PORTFOLIOS,"explicit_nav_reconstructions":recovered,"windows":windows}
    private_write(Path("historical-output/issuer-screen.json"),report)
    for w in windows:
        print(w["start"],w["end"])
        for n,v in w["portfolios"].items():
            m=v["base"]
            print(n,"annual",round(m["annualized_return_pct"],2),"drawdown (monthly)",round(m["monthly_max_drawdown_pct"],2),
                 "Sharpe (cash rate 0)",round(m["illustrative_zero_cash_rate_sharpe"],2),"double cost annual",round(v["double_cost"]["annualized_return_pct"],2))
if __name__=="__main__":
    main()
