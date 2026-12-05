"""Describe equal, contiguous date windows from a Search Console daily export."""
import argparse,csv,hashlib,io,json,math
from datetime import date,timedelta
from pathlib import Path
from zipfile import ZipFile

def load(path):
    p=Path(path)
    if p.stat().st_size>20_000_000:raise ValueError("Input too large")
    if p.suffix.lower()!=".zip":return p.read_bytes()
    with ZipFile(p) as z:
        entries=[x for x in z.infolist() if x.filename in ("Grafik.csv","Chart.csv")]
        if len(entries)!=1 or entries[0].file_size>20_000_000:raise ValueError("Daily export missing or ambiguous")
        return z.read(entries[0])

def parse(raw):
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig"),newline=""))
    headers=reader.fieldnames or []
    if len(headers)!=len(set(headers)):raise ValueError("Duplicate headers")
    cols=[]
    for names in (("Tarih","Date"),("Tıklamalar","Clicks"),("Gösterimler","Impressions"),("Pozisyon","Position")):
        options=[x for x in names if x in headers]
        if len(options)!=1:raise ValueError("Missing or ambiguous daily column")
        cols.append(options[0])
    out={}
    for row in reader:
        if None in row or any(row[c] is None for c in cols):raise ValueError("Malformed daily row")
        d=date.fromisoformat(row[cols[0]])
        c,n,p=int(row[cols[1]]),int(row[cols[2]]),float(row[cols[3]])
        if d in out or not 0<=c<=n or not math.isfinite(p) or p<0 or (n and p<1):raise ValueError("Invalid or duplicate daily row")
        out[d]=(c,n,p)
    if not out:raise ValueError("Empty daily export")
    return out

def compare(rows,days=28,end=None):
    if not 7<=days<=90:raise ValueError("Window must be 7–90 days")
    end=date.fromisoformat(end) if end else max(rows)
    def window(last):
        dates=[last-timedelta(days=i) for i in range(days)]
        if any(d not in rows for d in dates):raise ValueError("Missing days")
        c=sum(rows[d][0] for d in dates);n=sum(rows[d][1] for d in dates)
        return {"start":min(dates).isoformat(),"end":last.isoformat(),"days":days,"clicks":c,"impressions":n,
                "ctr":c/n if n else None,"position":sum(rows[d][1]*rows[d][2] for d in dates)/n if n else None}
    current=window(end);baseline=window(end-timedelta(days=days))
    def pct(k):return (current[k]-baseline[k])/baseline[k]*100 if baseline[k] else None
    return {"baseline":baseline,"current":current,"delta":{"clicks_pct":pct("clicks"),"impressions_pct":pct("impressions"),
            "ctr_percentage_points":100*(current["ctr"]-baseline["ctr"]) if current["ctr"] is not None and baseline["ctr"] is not None else None},
            "status":"descriptive_only","causal_effect_verified":False,
            "limitations":"No control group or verified intervention; export may contain preliminary days. Position uses rounded daily averages. No conversion or revenue inference."}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("input");p.add_argument("--days",type=int,default=28);p.add_argument("--end")
    x=p.parse_args();raw=load(x.input)
    print(json.dumps({"source_sha256":hashlib.sha256(raw).hexdigest(),**compare(parse(raw),x.days,x.end)},ensure_ascii=False,indent=2,allow_nan=False))

if __name__=="__main__":main()
