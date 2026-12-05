"""Bounded Chromium DOM inspection for an explicitly trusted public origin."""
import argparse
import hashlib
import json
import os
import re
import time
from urllib.parse import unquote,urljoin,urlsplit
from crawl import fetch, normalized, origin, Head, now


def render(site,max_requests=20,delay=.25,settle_ms=1000,allow_loopback=False):
    from playwright.sync_api import sync_playwright
    if not 1<=max_requests<=60 or not .25<=delay<=5 or not 0<=settle_ms<=3000:
        raise ValueError("Invalid render budget")
    site=normalized(site)
    scope=origin(site)
    robot_url=urljoin(site,"/robots.txt")
    status,_,raw,_=fetch(robot_url,allow_loopback)
    if status not in (200,404,410):
        raise ValueError("Robots policy unavailable; render stopped")
    denies=[]
    for line in raw.decode("utf-8",errors="replace").splitlines() if status==200 else []:
        name,_,value=line.split("#",1)[0].partition(":")
        value=unquote(value.strip())
        if name.strip().lower()=="disallow" and value:
            if len(value)>512 or value.count("*")>4:raise ValueError("Unsupported robots policy")
            end=value.endswith("$")
            denies.append(re.compile("^"+re.escape(value[:-1] if end else value).replace(r"\*",".*")+("$" if end else "")))
    def allowed(url):
        p=urlsplit(url); path=p.path+("?" + p.query if p.query else "")
        return not any(r.search(path) or r.search(unquote(path)) for r in denies)
    if not allowed(site):raise ValueError("Target denied by conservative robots policy")
    requests=[]; blocked=[]; static=None; started=now()
    with sync_playwright() as pw:
        options={"headless":True,"proxy":{"server":"http://127.0.0.1:1"},"args":["--disable-background-networking","--disable-sync"]}
        if os.environ.get("CHROMIUM_PATH"):options["executable_path"]=os.environ["CHROMIUM_PATH"]
        browser=pw.chromium.launch(**options)
        try:
            context=browser.new_context(service_workers="block",accept_downloads=False)
            context.route_web_socket("**/*",lambda ws: ws.close())
            def handle(route):
                nonlocal static
                req=route.request
                try:
                    u=normalized(req.url)
                    if req.method!="GET" or origin(u)!=scope or not allowed(u):
                        blocked.append({"url":req.url,"reason":"method, origin or robots policy"})
                        route.abort();return
                    if len(requests)>=max_requests:
                        blocked.append({"url":req.url,"reason":"request budget"});route.abort();return
                    time.sleep(delay)
                    record={"url":u,"observed_at":now()};requests.append(record)
                    code,headers,body,ip=fetch(u,allow_loopback)
                    record.update({"status":code,"ip":ip,"sha256":hashlib.sha256(body).hexdigest()})
                    if 300<=code<400:
                        blocked.append({"url":u,"reason":"redirect not followed"});route.abort();return
                    if req.resource_type=="document" and u==site and code==200:
                        parser=Head();parser.feed(body.decode("utf-8",errors="replace"))
                        static={"title":"".join(parser.title).strip(),"canonicals":parser.canonicals,"hreflang":parser.alternates,"robots":parser.robots}
                    safe_headers={k:v for k,v in headers.items() if k in ("content-type","content-security-policy","x-content-type-options","cache-control","referrer-policy","permissions-policy")}
                    route.fulfill(status=code,headers=safe_headers,body=body)
                except Exception as e:
                    blocked.append({"url":req.url,"reason":type(e).__name__});route.abort()
            context.route("**/*",handle)
            page=context.new_page()
            errors=[]
            page.on("pageerror",lambda error: errors.append(str(error)[:200]))
            page.goto(site,wait_until="domcontentloaded",timeout=60000)
            page.wait_for_timeout(settle_ms)
            dom=page.evaluate("""() => ({
              title: document.title,
              canonicals: Array.from(document.querySelectorAll('head link[rel~="canonical"]')).map(e=>e.getAttribute('href')),
              hreflang: Array.from(document.querySelectorAll('head link[rel~="alternate"][hreflang]')).map(e=>[e.getAttribute('hreflang'),e.getAttribute('href')]),
              robots: Array.from(document.querySelectorAll('head meta[name="robots" i]')).map(e=>e.content),
              body_text_length: document.body?.innerText.length ?? 0
            })""")
            context.close()
        finally:browser.close()
    if static is None:raise ValueError("No verified document response")
    return {"site":site,"started_at":started,"finished_at":now(),"static":static,"dom":dom,
            "requests":requests,"blocked":blocked,"page_errors":errors,
            "complete":not blocked and not errors,
            "limitations":"Same-origin GETs only; scripts and third-party resources may be blocked. Bounded DOM observation, not Googlebot rendering, real-user experience, index status or performance benchmark. Use only trusted origins in an isolated worker."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("site");p.add_argument("--max-requests",type=int,default=20);p.add_argument("--delay",type=float,default=.25);p.add_argument("--settle-ms",type=int,default=1000)
    x=p.parse_args()
    try:
        result=render(x.site,x.max_requests,x.delay,x.settle_ms)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0 if result["complete"] else 2
    except Exception as e:
        print(json.dumps({"status":"failed","error":type(e).__name__,"detail":str(e)[:300]}));return 2

if __name__=="__main__":raise SystemExit(main())
