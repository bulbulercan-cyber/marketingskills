"""Separate country and query-script views of observed search demand; no cross-table joins."""
import argparse,csv,hashlib,io,json,unicodedata
from pathlib import Path
from zipfile import ZipFile
from demand import parse

def script(value):
    found=set()
    for c in value:
        if not c.isalpha():continue
        name=unicodedata.name(c,"")
        group=next((s for s in ("LATIN","CYRILLIC","ARABIC","GREEK","HEBREW","DEVANAGARI","ARMENIAN","GEORGIAN","HANGUL","HIRAGANA","KATAKANA","CJK") if name.startswith(s)),"OTHER")
        found.add(group)
    return "+".join(sorted(found)) if found else "NO_LETTERS"

def summarize(rows):
    groups={}
    for r in rows:
        name=script(r["key"])
        g=groups.setdefault(name,{"script":name,"rows":0,"clicks":0,"impressions":0})
        g["rows"]+=1;g["clicks"]+=r["clicks"];g["impressions"]+=r["impressions"]
    for g in groups.values():g["ctr"]=g["clicks"]/g["impressions"] if g["impressions"] else None
    return sorted(groups.values(),key=lambda g:(-g["impressions"],g["script"]))

def countries(raw):
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig"),newline=""))
    names=reader.fieldnames or []
    aliases=[("Ülke","Country"),("Tıklamalar","Clicks"),("Gösterimler","Impressions"),("Pozisyon","Position")]
    if len(names)!=len(set(names)) or any(sum(x in names for x in a)!=1 for a in aliases):raise ValueError("Invalid country columns")
    cols=[next(x for x in a if x in names) for a in aliases]
    mapped=io.StringIO(newline="")
    w=csv.writer(mapped);w.writerow(["Top queries","Clicks","Impressions","Position"])
    for row in reader:
        if None in row or any(row[c] is None for c in cols):raise ValueError("Malformed country row")
        w.writerow([row[c] for c in cols])
    out=parse(mapped.getvalue().encode(),"query")
    return sorted([{"country":r["key"],"clicks":r["clicks"],"impressions":r["impressions"],"position":r["position"],
                    "ctr":r["clicks"]/r["impressions"] if r["impressions"] else None} for r in out],key=lambda r:(-r["impressions"],r["country"]))

def run(path):
    p=Path(path)
    if p.stat().st_size>20_000_000:raise ValueError("Input too large")
    with ZipFile(p) as z:
        def get(aliases):
            matches=[x for x in z.infolist() if x.filename in aliases]
            if len(matches)!=1 or matches[0].file_size>20_000_000:raise ValueError("Missing or ambiguous export member")
            return z.read(matches[0])
        q=get(("Queries.csv","Sorgular.csv"));c=get(("Countries.csv","Ülkeler.csv"))
    return {"country_source_sha256":hashlib.sha256(c).hexdigest(),"query_source_sha256":hashlib.sha256(q).hexdigest(),
            "countries":countries(c),"query_scripts":summarize(parse(q,"query")),
            "limitations":"Country and query views are separate aggregates; no query-country join. Script is not language or nationality. Impressions are not people or new buyers. No external demand volume inferred."}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("input");a=p.parse_args()
    print(json.dumps(run(a.input),ensure_ascii=False,indent=2,allow_nan=False))

if __name__=="__main__":main()
