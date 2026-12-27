"""Descriptive academic portfolio screening, never a tradable backtest."""
import csv
import hashlib
import json
import math
import statistics
from pathlib import Path
from zipfile import ZipFile
from research_lab import private_write

ROOT = Path(".research-cache/french")
SOURCES={
 "momentum":"6_Portfolios_ME_Prior_12_2_CSV.zip",
 "reversal":"6_Portfolios_ME_Prior_1_0_CSV.zip",
 "market":"F-F_Research_Data_Factors_CSV.zip",
 "five_factor":"F-F_Research_Data_5_Factors_2x3_CSV.zip"
}
WINDOWS=((199001,199912),(200001,200912),(201001,201912),(202001,202512),(199001,202512))

def load(path):
    # First monthly value-weighted table only; stop at its end.
    with ZipFile(path) as z:
        name=z.namelist()[0]
        lines=z.read(name).decode("latin-1").splitlines()
    rows={}
    for row in csv.reader(lines):
        if row and len(row[0].strip())==6 and row[0].strip().isdigit():
            y=int(row[0].strip())
            if rows and y<=next(reversed(rows)):
                break
            values=[float(x)/100 for x in row[1:]]
            if any(x < -.9 for x in values):
                raise ValueError(f"Missing or invalid return in {path.name} {y}")
            rows[y]=values
        elif rows:
            break
    return rows

def stats(returns,rf,monthly_cost=0):
    net=[r-monthly_cost for r in returns]
    wealth=peak=1.; dd=0.
    for r in net:
        wealth*=1+r
        peak=max(wealth,peak)
        dd=max(dd,1-wealth/peak)
    excess=[r-f for r,f in zip(net,rf)]
    return {"annualized_return_pct":100*(wealth**(12/len(net))-1),
            "monthly_marked_max_drawdown_pct":100*dd,
            "excess_sharpe":statistics.mean(excess)/statistics.stdev(excess)*math.sqrt(12),
            "months":len(net)}

def main():
    data={k:load(ROOT/f) for k,f in SOURCES.items()}
    windows=[]
    for lo,hi in WINDOWS:
        dates=[d for d in data["market"] if lo<=d<=hi]
        assert dates and dates[0]==lo and dates[-1]==hi
        assert all(d in series for series in data.values() for d in dates)
        rf=[data["market"][d][3] for d in dates]
        market=[data["market"][d][0]+data["market"][d][3] for d in dates]
        cand={"large_cap_momentum_winner":[data["momentum"][d][5] for d in dates],
              "large_cap_prior_month_loser":[data["reversal"][d][3] for d in dates]}
        row={"period":f"{lo}-{hi}","market":stats(market,rf),
             "portfolio_gross":{k:stats(v,rf) for k,v in cand.items()},
             "illustrative_25bps_monthly_cost":{k:stats(v,rf,.0025) for k,v in cand.items()},
             "annualized_arithmetic_factor_premia_pct":{
                 "value_HML":statistics.mean(data["five_factor"][d][2] for d in dates)*1200,
                 "profitability_RMW":statistics.mean(data["five_factor"][d][3] for d in dates)*1200,
                 "conservative_investment_CMA":statistics.mean(data["five_factor"][d][4] for d in dates)*1200}}
        windows.append(row)
    report={"classification":"Academic portfolios, retrospective, gross research only; not executable securities, no promised alpha.",
       "sources":{k:{"url":"https://mba.tuck.dartmouth.edu/pages/faculty/Ken.french/ftp/"+f,
                     "sha256":hashlib.sha256((ROOT/f).read_bytes()).hexdigest()} for k,f in SOURCES.items()},
       "notes":["Monthly drawdown underestimates intra-month risk.",
        "Illustrative flat monthly cost is not estimated turnover or realistic cost.",
        "Factor premia are long-short research spreads, not long-only account profits.",
        "The historical investor universe is not yet reproduced with point-in-time tradeable data."],
       "windows":windows}
    private_write(Path("historical-output/academic-screen.json"),report)
    for w in windows:
        print(w["period"],"market",round(w["market"]["annualized_return_pct"],2),
              "momentum",round(w["portfolio_gross"]["large_cap_momentum_winner"]["annualized_return_pct"],2),
              "reversal",round(w["portfolio_gross"]["large_cap_prior_month_loser"]["annualized_return_pct"],2),
              "momentum after cost",round(w["illustrative_25bps_monthly_cost"]["large_cap_momentum_winner"]["annualized_return_pct"],2),
              "reversal after cost",round(w["illustrative_25bps_monthly_cost"]["large_cap_prior_month_loser"]["annualized_return_pct"],2),
              "factors", {k:round(v,2) for k,v in w["annualized_arithmetic_factor_premia_pct"].items()})
    print("Academic screening only — this does not validate a tradeable strategy.")
if __name__=="__main__":
    main()
