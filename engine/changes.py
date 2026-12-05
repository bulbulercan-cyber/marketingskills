"""Compare distinct observed crawls without treating incomplete coverage as deletion."""
import argparse,json
from datetime import datetime
from pathlib import Path
from planner import digest

FIELDS=("status","title","canonical","hreflang","indexable","robotsAllowed")
def compare(before,after):
    a=before.get("collection",before);b=after.get("collection",after)
    if a["site"]!=b["site"] or a["runId"]==b["runId"]:raise ValueError("Distinct runs for same site required")
    if datetime.fromisoformat(a["startedAt"])>=datetime.fromisoformat(b["startedAt"]):raise ValueError("Chronological order required")
    def index(doc):
        r={p["url"]:p for p in doc["observations"]}
        if len(r)!=len(doc["observations"]):raise ValueError("Duplicate observations")
        return r
    x,y=index(a),index(b);shared=sorted(x.keys()&y.keys());changes=[];unknown=[]
    for u in shared:
        for k in FIELDS:
            if k not in x[u] or k not in y[u]:unknown.append({"url":u,"field":k});continue
            if x[u][k]!=y[u][k]:changes.append({"url":u,"field":k,"before":x[u][k],"after":y[u][k]})
    return {"site":a["site"],"before_run":a["runId"],"after_run":b["runId"],"before_sha256":digest(a),"after_sha256":digest(b),
            "matched_pages":len(shared),"observed_changes":changes,"unknown_fields":unknown,
            "only_observed_before":sorted(x.keys()-y.keys()),"only_observed_after":sorted(y.keys()-x.keys()),
            "complete":bool(a.get("complete") and b.get("complete") and not unknown and shared),
            "limitations":"Observed metadata only; unmatched URLs are not proof of deletion or publication."}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("before");p.add_argument("after");a=p.parse_args()
    docs=[json.loads(Path(f).read_text(encoding="utf-8")) for f in (a.before,a.after)]
    print(json.dumps(compare(*docs),ensure_ascii=False,indent=2,allow_nan=False))

if __name__=="__main__":main()
