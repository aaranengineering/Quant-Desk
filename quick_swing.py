"""Three-session retrospective earnings growth diagnostic; not trade approval."""
from pathlib import Path
import json
from quantdesk import Bar
from issuer_events import FACTS,evaluate
from event_lab import PRICE_CACHE
from research_lab import digest,private_write

if __name__=="__main__":
    payload=json.loads(PRICE_CACHE.read_text())
    data={n:[Bar(**b) for b in rows] for n,rows in payload["bars"].items()}
    if digest(data)[1]!=payload["sha256"]:
        raise SystemExit("Cache integrity failed")
    report=evaluate(data,json.loads(FACTS.read_text()),hold=3)
    report["classification"]="Retrospective three-session user-requested short-duration diagnostic; small sample and already inspected data."
    private_write(Path("historical-output/issuer-earnings-3day.json"),report)
    print(json.dumps({"classification":report["classification"],"summary":report["summary"]},indent=2))
