"""Private local desk dashboard, generated from research results; no network."""
import html
import json
from pathlib import Path
from research_lab import private_write

DIR=Path("historical-output")
OUT=DIR/"desk.html"

def read(name,default):
    p=DIR/name
    return json.loads(p.read_text()) if p.is_file() else default

def pct(x):
    return "—" if x is None else f"{x:.2f}%"

def decimal(x):
    return "—" if x is None else f"{x:.2f}"

def main():
    register=read("trial-register.json",{"trials":[],"approved_for_paper_execution":[],"count":0})
    intraday=read("intraday-lab.json",{})
    approvals=register.get("approved_for_paper_execution",[])
    active=read("active-stock-lab.json",{})
    shadow_files=sorted(p for p in (DIR/"shadow").glob("20*.json"))
    shadow=json.loads(shadow_files[-1].read_text()) if shadow_files else {}
    rehearsal=read("shadow/rehearsal.json",{})
    radar_rows="".join(f"<tr><td>{html.escape(n)}</td><td>{pct(x['close_to_close_pct'])}</td><td>{decimal(x['opening_relative_volume'])}×</td><td>{pct(x['session_range_pct'])}</td></tr>" for n,x in shadow.get("radar",{}).items())
    shadow_text=f"Last captured session: {shadow['session']} · {len(shadow_files)} forward sessions. Observations only." if shadow else ("Historical rehearsal verified; waiting for first prospective session." if rehearsal else "Waiting for a validated rehearsal.")
    
    completed=len(list(Path(".research-cache/intraday-chunks").glob("*.json")))
    cells=[]
    for w in intraday.get("windows",[]):
        for name,t in w["trials"].items():
            x=t["base"];stress=t["double_cost"];comp=t["unconditional_benchmark"]
            status="Screen pass only" if t["screen_pass"] else "Rejected"
            cells.append(f"<tr><td>{html.escape(name.replace('_',' ').title())}</td><td>{w['start']} – {w['end']}</td><td>{pct(x['return_pct'])}</td><td>{pct(stress['return_pct'])}</td><td>{pct(x['day_end_max_drawdown_pct'])}</td><td>{decimal(x['mean_net_trade_bps'])}</td><td>{x['trades']}</td><td>{pct(comp['return_pct'])}</td><td>{status}</td></tr>")
    for w in active.get("windows",[]):
        x=w["relative_volume_orb"];stress=w["double_cost"];comp=w["unfiltered_matched_orb"]
        cells.append(f"<tr><td>Relative volume ORB</td><td>{w['start']} – {w['end']}</td><td>{pct(x['return_pct'])}</td><td>{pct(stress['return_pct'])}</td><td>{pct(x['day_end_max_drawdown_pct'])}</td><td>{decimal(x['mean_net_bps'])}</td><td>{x['trades']}</td><td>{pct(comp['return_pct'])}</td><td>Rejected</td></tr>")
    body="".join(cells) or '<tr><td colspan="9">Intraday development data is being validated. No performance reported yet.</td></tr>'
    register_rows="".join(f"<li><span>{html.escape(x['id'])}</span><span>{html.escape(x['classification'])}</span></li>" for x in register["trials"])
    status="NO APPROVED STRATEGY" if not approvals else "STRATEGIES ON RESEARCH REGISTER"
    next_text=("Independent forward validation still required." if intraday else
               f"{completed}/12 validated intraday chunks; no results yet.")
    # Use local HTML only; no sensitive content uploaded.
    markup=f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Aaran's Quant Desk</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#0c1320;color:#e9eef6;font:15px system-ui;line-height:1.5}}
main{{max-width:1240px;padding:32px 24px;margin:auto}}h1{{font-size:clamp(32px,5vw,48px);letter-spacing:-.055em;margin:0}}
h2{{font-size:20px;margin:0 0 10px}}small{{color:#8c9db3;letter-spacing:.12em;text-transform:uppercase}}
.top{{display:flex;gap:20px;align-items:center;justify-content:space-between;flex-wrap:wrap}}.pill{{border:1px solid #52735c;padding:8px 14px;border-radius:999px;color:#83e2a9}}
.panel{{background:#141e2e;border:1px solid #28374d;border-radius:12px;padding:20px;margin-top:20px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(195px,1fr));gap:14px;margin-top:18px}}
.card{{background:#172235;border:1px solid #2d3e53;padding:18px;border-radius:10px}}.card strong{{display:block;font-size:23px}}
.muted{{color:#a9b8ca}}.amber{{color:#f4b968}}.green{{color:#73e6a5}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(205px,1fr));gap:12px}}.grid p{{margin:6px 0}}
.scroll{{overflow:auto}}table{{border-collapse:collapse;min-width:930px;width:100%;text-align:left;font-size:14px}}
th,td{{padding:10px 8px;border-bottom:1px solid #304058}}th{{color:#aabed3;font-size:11px;text-transform:uppercase;letter-spacing:.06em}}
li{{display:flex;justify-content:space-between;gap:14px;border-bottom:1px solid #293950;padding:9px 0}}ul{{padding-left:0;list-style:none}}
a{{color:#a9cffd}}footer{{margin:20px 0;color:#93a2b7;font-size:13px}}
</style></head><body><main>
<div class="top"><div><small>Research terminal / Sandbox</small><h1>Aaran's Quant Desk</h1><p class="muted">Intraday and 1–5 session research · USD simulation · no deposits</p></div><span class="pill">PAPER ONLY</span></div>
<div class="cards"><div class="card"><small>Operator state</small><strong class="amber">{status}</strong></div>
<div class="card"><small>Recorded strategy trials</small><strong>{register.get('count',0)}</strong></div>
<div class="card"><small>Approved for paper</small><strong class="green">{len(approvals)}</strong></div>
<div class="card"><small>Data and evidence</small><p>{html.escape(next_text)}</p></div></div>
<section class="panel"><h2>Four desk roles</h2><div class="grid">
<div><small>01 · Research</small><p>Short-duration hypotheses from published studies and original market data.</p></div>
<div><small>02 · Skeptic</small><p>Independent tests, cost stress, no silent curve fitting or future data.</p></div>
<div><small>03 · Risk</small><p>Long-only, max 25% per instrument, 75% total; halt on 15% day-end drawdown.</p></div>
<div><small>04 · Operator</small><p class="amber">Flat. No broker orders. Only qualified prospective paper studies advance.</p></div></div></section>
<section class="panel"><h2>Intraday evidence</h2><p class="muted">Development results, not forecasts. Returns include estimated cost. Drawdowns are day-end marks; actual trading risk can be greater.</p>
<div class="scroll"><table><thead><tr><th>Trial</th><th>Window</th><th>Return</th><th>Double cost</th><th>Drawdown</th><th>Mean trade (bps)</th><th>Fills</th><th>Benchmark</th><th>Gate</th></tr></thead><tbody>{body}</tbody></table></div></section>
<section class="panel"><h2>Forward market radar</h2><p class="muted">{html.escape(shadow_text)}</p><div class="scroll"><table><thead><tr><th>Instrument</th><th>Close to close</th><th>Opening relative volume</th><th>Session range</th></tr></thead><tbody>{radar_rows or '<tr><td colspan="4">No forward market session captured yet.</td></tr>'}</tbody></table></div></section>
<section class="panel"><h2>Trial register</h2><ul>{register_rows or '<li>No trials recorded.</li>'}</ul><p class="muted">No failed trial is silently discarded. Source, cache and private data provenance are kept in local JSON reports. Read the <a href="../DESK.md">operating model</a>.</p></section>
<footer>Research only. Never a recommendation, guarantee, or live trading system. Local report; not uploaded to GitHub.</footer></main></body></html>"""
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(markup,encoding="utf-8")
    print("Private dashboard generated:",OUT)

if __name__=="__main__":
    main()
