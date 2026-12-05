"""Bounded read-only Google APIs and Crossref research. No credentials in reports."""
import argparse
import hashlib
import json
import os
import re
from datetime import date
from urllib.parse import quote, urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

MAX_BYTES = 8_000_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_json(url, payload=None, token=None):
    headers = {"Accept": "application/json", "User-Agent": "KaiMoiMarketing/0.3"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if payload is not None:
        headers["Content-Type"] = "application/json"
    req = Request(url, data=None if payload is None else json.dumps(payload, allow_nan=False).encode(),
                  headers=headers, method="GET" if payload is None else "POST")
    try:
        with build_opener(NoRedirect()).open(req, timeout=20) as response:
            raw = response.read(MAX_BYTES + 1)
    except HTTPError as exc:
        raise RuntimeError("Provider HTTP " + str(exc.code)) from None
    except (URLError, TimeoutError, OSError):
        raise RuntimeError("Provider network failure") from None
    if len(raw) > MAX_BYTES:
        raise ValueError("Provider response exceeds size limit")
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def token(name):
    value = os.environ.get(name, "")
    if not value or any(c.isspace() for c in value):
        raise ValueError("Missing or malformed credential: " + name)
    return value


def period(start, end):
    a, b = date.fromisoformat(start), date.fromisoformat(end)
    if a > b or (b-a).days > 366:
        raise ValueError("Invalid date interval (max 367 days inclusive)")


def gsc(site, start, end, dimension, max_pages=3, page_size=1000):
    period(start, end)
    if dimension not in ("query", "page", "country", "device", "date"):
        raise ValueError("Unsupported GSC dimension")
    if not site or len(site) > 2048 or not site.startswith(("sc-domain:", "https://", "http://")):
        raise ValueError("Invalid Search Console property")
    if not 1 <= max_pages <= 20 or not 1 <= page_size <= 25000:
        raise ValueError("Invalid page budget")
    secret = token("GSC_ACCESS_TOKEN")
    endpoint = "https://searchconsole.googleapis.com/webmasters/v3/sites/" + quote(site, safe="") + "/searchAnalytics/query"
    rows, hashes, seen = [], [], set()
    exhausted = False
    for n in range(max_pages):
        body = {"startDate":start, "endDate":end, "dimensions":[dimension], "type":"web",
                "rowLimit":page_size, "startRow":n*page_size, "dataState":"final"}
        doc, digest = request_json(endpoint, body, secret)
        batch = doc.get("rows", [])
        if not isinstance(batch, list) or len(batch)>page_size:
            raise ValueError("Unexpected GSC response")
        for row in batch:
            key = tuple(row["keys"])
            if len(key) != 1 or key in seen:
                raise ValueError("Duplicate or malformed GSC row")
            seen.add(key)
            rows.append(row)
        hashes.append(digest)
        if len(batch) < page_size:
            exhausted = True
            break
    return {"provider":"gsc","property":site,"start":start,"end":end,"dimension":dimension,
            "rows":rows,"response_sha256":hashes,"pagination_exhausted":exhausted,
            "limitations":"Provider may omit anonymous queries and truncate Search Analytics data; exhaustion does not imply full search demand."}


def ga4(property_id, start, end, max_pages=3, page_size=1000):
    period(start,end)
    if not re.fullmatch(r"[0-9]{1,20}",property_id):
        raise ValueError("Expected numeric GA4 property ID")
    if not 1 <= max_pages <= 20 or not 1 <= page_size <= 10000:
        raise ValueError("Invalid page budget")
    secret = token("GA4_ACCESS_TOKEN")
    endpoint = "https://analyticsdata.googleapis.com/v1beta/properties/" + property_id + ":runReport"
    rows, hashes, seen = [], [], set()
    exhausted = False
    total = None
    for n in range(max_pages):
        body = {"dateRanges":[{"startDate":start,"endDate":end}],
                "dimensions":[{"name":"date"},{"name":"sessionSourceMedium"}],
                "metrics":[{"name":"sessions"},{"name":"keyEvents"}],
                "orderBys":[{"dimension":{"dimensionName":"date"}},{"dimension":{"dimensionName":"sessionSourceMedium"}}],
                "limit":str(page_size),"offset":str(n*page_size)}
        doc,digest = request_json(endpoint,body,secret)
        batch=doc.get("rows",[])
        count=doc.get("rowCount",0)
        if not isinstance(count,int) or count<0 or (total is not None and total!=count) or len(batch)>page_size:
            raise ValueError("Inconsistent GA4 pagination")
        total=count
        for row in batch:
            key=tuple(x["value"] for x in row["dimensionValues"])
            if len(key)!=2 or key in seen:
                raise ValueError("Duplicate or malformed GA4 row")
            seen.add(key); rows.append(row)
        hashes.append(digest)
        if len(rows)>=total:
            exhausted=True
            break
        if not batch:
            raise ValueError("GA4 returned an empty page before rowCount")
    return {"provider":"ga4","property":property_id,"start":start,"end":end,
            "rows":rows,"row_count":total,"response_sha256":hashes,"pagination_exhausted":exhausted,
            "limitations":"Aggregate session and key-event counts; not attribution or unique buyer counts. Provider thresholding and reporting settings apply."}


def research(query, since, limit=20):
    if not query.strip() or len(query)>300 or not 1<=limit<=100:
        raise ValueError("Invalid research query or limit")
    date.fromisoformat(since)
    params={"query.bibliographic":query,"filter":"from-pub-date:"+since,
            "rows":limit,"sort":"relevance","select":"DOI,title,published,type,URL"}
    doc,digest=request_json("https://api.crossref.org/works?"+urlencode(params))
    items=doc["message"]["items"]
    if not isinstance(items,list) or len(items)>limit:
        raise ValueError("Unexpected Crossref result")
    return {"provider":"crossref","query":query,"since":since,"response_sha256":digest,
            "records":items,"limitations":"Metadata discovery only; publication dates and topical relevance require review. No paper quality or causal finding inferred."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    for name in ("gsc","ga4"):
        a=sub.add_parser(name);a.add_argument("property");a.add_argument("--start",required=True);a.add_argument("--end",required=True)
        a.add_argument("--max-pages",type=int,default=3);a.add_argument("--page-size",type=int,default=1000)
        if name=="gsc":a.add_argument("--dimension",choices=["query","page","country","device","date"],required=True)
    a=sub.add_parser("research");a.add_argument("query");a.add_argument("--since",required=True);a.add_argument("--limit",type=int,default=20)
    x=p.parse_args()
    try:
        if x.cmd=="gsc":result=gsc(x.property,x.start,x.end,x.dimension,x.max_pages,x.page_size)
        elif x.cmd=="ga4":result=ga4(x.property,x.start,x.end,x.max_pages,x.page_size)
        else:result=research(x.query,x.since,x.limit)
        print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
        return 2 if result.get("pagination_exhausted") is False else 0
    except (ValueError,RuntimeError,KeyError,TypeError) as exc:
        print(json.dumps({"status":"failed","error":str(exc)[:300]}))
        return 2


if __name__=="__main__":
    raise SystemExit(main())
