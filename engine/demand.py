"""Rank observed search opportunities from a real GSC CSV or export ZIP, offline."""
import argparse
import csv
import hashlib
import io
import json
import math
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

FIELDS = {
    'query': ('En çok yapılan sorgular', 'Top queries'),
    'page': ('En alakalı sayfalar', 'Top pages'),
}
METRICS = [('Tıklamalar','Clicks'), ('Gösterimler','Impressions'), ('Pozisyon','Position')]
MAX = 20_000_000


def parse(raw, kind):
    if len(raw) > MAX:
        raise ValueError('CSV exceeds size limit')
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig'), newline=''))
    headers = reader.fieldnames or []
    if len(headers) != len(set(headers)):
        raise ValueError('Duplicate headers')
    cols = []
    for aliases in [FIELDS[kind], *METRICS]:
        matched = [h for h in aliases if h in headers]
        if len(matched) != 1:
            raise ValueError('Missing or ambiguous column: '+str(aliases))
        cols.append(matched[0])
    seen, rows = set(), []
    for line in reader:
        if None in line or any(line[c] is None for c in cols):
            raise ValueError('Malformed CSV row')
        key = line[cols[0]].strip()
        c, i, p = int(line[cols[1]]), int(line[cols[2]]), float(line[cols[3]])
        if not key or key in seen or not 0 <= c <= i or not math.isfinite(p) or p < 0 or (i and p < 1):
            raise ValueError('Invalid or duplicate observation')
        seen.add(key)
        rows.append({'key':key,'clicks':c,'impressions':i,'position':p})
    if not rows:
        raise ValueError('No observations')
    return rows


def analyze(rows, min_impressions=100):
    if min_impressions < 1:
        raise ValueError('Minimum impressions must be positive')
    def band(p):
        return next((b for b in (3,5,10,20,50,100) if p <= b), 101)
    peers = defaultdict(lambda: [0,0,0])
    for r in rows:
        if r['impressions'] >= min_impressions:
            group = peers[band(r['position'])]
            group[0] += r['clicks']; group[1] += r['impressions']; group[2] += 1
    opportunities = []
    for r in rows:
        if r['impressions'] < min_impressions:
            continue
        c,i,n = peers[band(r['position'])]
        if n < 6 or i-r['impressions'] < 1000:
            continue
        actual = r['clicks']/r['impressions']
        peer = (c-r['clicks'])/(i-r['impressions'])
        gap = (peer-actual)*r['impressions']
        if gap > 0:
            opportunities.append({**r,'ctr':round(actual,6),'peer_ctr':round(peer,6),'peer_rows':n-1,'peer_impressions':i-r['impressions'],'relative_click_gap':round(gap,2),'action':'Inspect SERP, intent and snippet; confirm before changing content.'})
    opportunities.sort(key=lambda x:(-x['relative_click_gap'],x['key']))
    return {'rows':len(rows),'eligible_rows':sum(r['impressions']>=min_impressions for r in rows),'observed_clicks':sum(r['clicks'] for r in rows),'observed_impressions':sum(r['impressions'] for r in rows),'opportunity_count':len(opportunities),'opportunities':opportunities}


def load(path, kind):
    path = Path(path)
    if path.stat().st_size > MAX:
        raise ValueError('Input exceeds size limit')
    if path.suffix.lower() != '.zip':
        return path.read_bytes()
    aliases = {'query':('Sorgular.csv','Queries.csv'),'page':('Sayfa sayısı.csv','Pages.csv')}[kind]
    with ZipFile(path) as z:
        entries = [x for x in z.infolist() if x.filename in aliases]
        if len(entries) != 1 or entries[0].file_size > MAX:
            raise ValueError('Missing, ambiguous or oversized export member')
        return z.read(entries[0])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input'); p.add_argument('--kind',choices=FIELDS,required=True); p.add_argument('--min-impressions',type=int,default=100)
    args=p.parse_args()
    raw=load(args.input,args.kind)
    report=analyze(parse(raw,args.kind),args.min_impressions)
    print(json.dumps({'kind':args.kind,'source_sha256':hashlib.sha256(raw).hexdigest(),'minimum_impressions':args.min_impressions,'method':'Leave-one-out impression-weighted peer CTR by average-position band; descriptive gap, not forecast. Export rows may be truncated; queries and pages are separate aggregates, not joinable. No new-customer identity or causal effect inferred.',**report},ensure_ascii=False,indent=2,allow_nan=False))


if __name__=='__main__':
    main()
