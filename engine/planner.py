"""Turn real audit or demand results into a deterministic, evidence-linked work queue."""
import argparse
import hashlib
import json
import math
from pathlib import Path

ACTIONS = {
 "HTTP_STATUS":"Inspect actual HTTP response and route configuration",
 "ROBOTS_BLOCKED":"Review intended crawl policy; do not remove blindly",
 "NOINDEX":"Review intended index policy; do not remove blindly",
 "EMPTY_TITLE":"Review page source and write a factual title",
 "CANONICAL_MISSING":"Check preferred URL policy before adding canonical",
 "CANONICAL_BAD_TARGET":"Verify target and intended canonical",
 "HREFLANG_NO_RETURN":"Verify alternate pair and locale mapping",
}
def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def plan(inputs,limit=100):
    if not 1<=limit<=10000:raise ValueError("Invalid task limit")
    tasks={}
    def add(kind,target,action,priority,evidence,score=None):
        if not isinstance(target,str) or not target.strip():raise ValueError("Missing target")
        identity=digest([kind,target,action])
        item={"id":identity,"kind":kind,"target":target,"action":action,"priority":priority,
              "evidence":[evidence],"status":"ready_for_review","write_authorized":False}
        if score is not None:item["descriptive_gap"]=score
        if identity in tasks:
            prior=tasks[identity]
            if evidence not in prior["evidence"]:prior["evidence"].append(evidence)
            if score is not None:prior["descriptive_gap"]=max(prior["descriptive_gap"],score)
        else:tasks[identity]=item
    for doc in inputs:
        fingerprint=digest(doc)
        if doc.get("kind") in ("query","page"):
            kind=doc["kind"]
            for r in doc["opportunities"]:
                gap=r["relative_click_gap"]
                if not isinstance(gap,(float,int)) or not math.isfinite(gap) or gap<=0:
                    raise ValueError("Invalid descriptive gap")
                add("search_"+kind,r["key"],"Review actual SERP, intent and snippet",3,
                    {"report_sha256":fingerprint,"source_sha256":doc["source_sha256"],"row":r},gap)
        elif "collection" in doc:
            audit=doc.get("audit")
            if not audit:
                add("collection",doc["collection"]["site"],"Collect missing evidence",0,{"report_sha256":fingerprint,"errors":doc["collection"].get("errors",[])})
                continue
            for f in audit["findings"]:
                severity=f["severity"]
                action="Collect missing evidence" if severity=="unknown" else ACTIONS.get(f["code"],"Review observed finding: "+f["code"])
                add("seo_"+f["code"],f["url"],action,0 if severity=="unknown" else 1 if severity=="high" else 2,
                    {"report_sha256":fingerprint,"finding":f})
            for e in doc["collection"].get("errors",[]):
                add("collection_error",e.get("url",doc["collection"]["site"]),"Investigate collection error",0,{"report_sha256":fingerprint,"error":e})
        else:raise ValueError("Unsupported report")
    ordered=sorted(tasks.values(),key=lambda x:(x["priority"],-x.get("descriptive_gap",0),x["id"]))
    return {"version":1,"total_candidates":len(ordered),"selected":len(ordered[:limit]),"tasks":ordered[:limit],
            "limitations":"Evidence-linked review queue, not execution, forecast, or proof of new customers. Query and page reports remain separate."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("reports",nargs="+");p.add_argument("--limit",type=int,default=100)
    a=p.parse_args()
    docs=[json.loads(Path(x).read_text(encoding="utf-8")) for x in a.reports]
    print(json.dumps(plan(docs,a.limit),ensure_ascii=False,indent=2,allow_nan=False))

if __name__=="__main__":main()
