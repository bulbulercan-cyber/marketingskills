"""Read-only, bounded, same-origin sitemap crawler; Python 3.10+, standard library."""
import argparse
import hashlib
import http.client
import ipaddress
import json
import socket
import re
import sqlite3
import ssl
import time
import xml.etree.ElementTree as ET
from collections import deque
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import unquote, urljoin, urlsplit, urlunsplit
from uuid import uuid4

UA = "KaiMoiAudit/0.2"
MAX_BODY = 2_000_000


def now():
    return datetime.now(timezone.utc).isoformat()


def normalized(value, base=None):
    p = urlsplit(urljoin(base or "", value))
    if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
        raise ValueError("Only HTTP(S) without credentials is allowed")
    _ = p.port  # reject malformed or out-of-range ports before scheduling
    if len(p.geturl()) > 4096 or any(ord(c) < 33 or ord(c) == 127 for c in p.geturl()):
        raise ValueError("Control characters or spaces in URL")
    return urlunsplit((p.scheme, p.netloc.lower(), p.path or "/", p.query, ""))


def origin(value):
    p = urlsplit(value)
    return p.scheme, p.hostname, p.port or (443 if p.scheme == "https" else 80)


def fetch(value, allow_loopback=False):
    p = urlsplit(value)
    scheme, host, port = origin(value)
    if not allow_loopback and port not in (80, 443):
        raise ValueError("Public crawl permits only ports 80 and 443")
    records = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    addresses = {r[4][0] for r in records}
    if not addresses or any(not ((ipaddress.ip_address(a).is_global and not ipaddress.ip_address(a).is_multicast) or
        (allow_loopback and ipaddress.ip_address(a).is_loopback)) for a in addresses):
        raise ValueError("Non-public destination refused")
    address = sorted(addresses)[0]
    cls = http.client.HTTPSConnection if scheme == "https" else http.client.HTTPConnection
    conn = cls(host, port, timeout=8, **({"context": ssl.create_default_context()} if scheme == "https" else {}))
    # Pin validated IP; HTTPS still verifies the original hostname and SNI.
    conn._create_connection = lambda _addr, timeout, source_address=None: socket.create_connection((address, port), timeout, source_address)
    try:
        conn.request("GET", p.path + ("?" + p.query if p.query else ""), headers={"User-Agent": UA, "Accept-Encoding": "identity"})
        res = conn.getresponse()
        headers = {k.lower(): ", ".join(res.headers.get_all(k)) for k in res.headers.keys()}
        if headers.get("content-encoding", "identity").lower() != "identity":
            raise ValueError("Unsupported content encoding")
        body = res.read(MAX_BODY + 1)
        if len(body) > MAX_BODY:
            raise ValueError("Response exceeds byte limit")
        return res.status, headers, body, address
    finally:
        conn.close()


class Head(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title, self.canonicals, self.alternates, self.robots = [], [], {}, []
        self.in_title = False
        self.in_body = False
        self.duplicate_language = False

    def handle_starttag(self, tag, attrs):
        if tag == "body":
            self.in_body = True
        if self.in_body:
            return
        a = dict(attrs)
        if tag == "title":
            self.in_title = True
        if tag == "meta" and (a.get("name") or "").lower() == "robots":
            self.robots.append(a.get("content") or "")
        if tag == "link":
            rel = (a.get("rel") or "").lower().split()
            if "canonical" in rel:
                self.canonicals.append(a.get("href") or "")
            if "alternate" in rel and a.get("hreflang"):
                lang = a["hreflang"].lower()
                if lang in self.alternates:
                    self.duplicate_language = True
                self.alternates[lang] = a.get("href") or ""

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag == "head":
            self.in_body = True

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)


def crawl(site, database, limit=20, delay=1.0, allow_loopback=False):
    if not 1 <= limit <= 1000 or not 0.25 <= delay <= 60:
        raise ValueError("limit 1–1000; delay 0.25–60 seconds")
    site = normalized(site)
    if urlsplit(site).query:
        raise ValueError("Starting URL must not contain a query")
    root = urlunsplit((*urlsplit(site)[:2], "/", "", ""))
    scope = origin(root)
    run_id = uuid4().hex
    db = sqlite3.connect(database)
    db.execute("CREATE TABLE IF NOT EXISTS evidence (run_id TEXT, url TEXT, kind TEXT, observed_at TEXT, status INTEGER, ip TEXT, sha256 TEXT, error TEXT)")
    observations, findings, errors = [], [], []
    requests = 0
    started = now()

    def get(u, kind):
        nonlocal requests
        if origin(u) != scope:
            raise ValueError("Cross-origin request refused")
        if requests:
            time.sleep(delay)
        requests += 1
        stamp = now()
        try:
            status, headers, body, ip = fetch(u, allow_loopback)
            db.execute("INSERT INTO evidence VALUES (?,?,?,?,?,?,?,?)", (run_id, u, kind, stamp, status, ip, hashlib.sha256(body).hexdigest(), None))
            db.commit()
            return status, headers, body
        except (OSError, ValueError, http.client.HTTPException) as e:
            errors.append({"url": u, "kind": kind, "error": str(e)})
            db.execute("INSERT INTO evidence VALUES (?,?,?,?,?,?,?,?)", (run_id, u, kind, stamp, None, None, None, str(e)))
            db.commit()
            return None

    def issue(u, code, detail):
        findings.append({"url": u, "code": code, "detail": detail})

    def report():
        return {"version": 1, "runId": run_id, "site": site, "startedAt": started,
                "finishedAt": now(), "requests": requests, "observations": observations,
                "findings": findings, "errors": errors, "complete": not errors,
                "limitations": "Bounded same-origin static HTTP crawl; no redirects, rendering, or search-index verification. Robots matching is deliberately conservative across groups."}

    try:
        robot_url = urljoin(root, "robots.txt")
        robot = get(robot_url, "robots")
        if robot is None or robot[0] not in (200, 404, 410):
            errors.append({"url": robot_url, "error": "robots policy unavailable; crawl stopped"})
            return report()
        lines = robot[2].decode("utf-8-sig", errors="replace").splitlines() if robot[0] == 200 else []
        denies = []
        for line in lines:
            key, _, value = line.split("#", 1)[0].partition(":")
            value = unquote(value.strip())
            if key.strip().lower() == "disallow" and value:
                if len(value) > 512 or value.count("*") > 4:
                    errors.append({"url": robot_url, "error": "robots rule exceeds safe parser limits"})
                    return report()
                anchor = value.endswith("$")
                pattern = value[:-1] if anchor else value
                denies.append(re.compile("^" + re.escape(pattern).replace(r"\*", ".*") + ("$" if anchor else "")))
        def allowed(u):
            p = urlsplit(u)
            path = p.path + ("?" + p.query if p.query else "")
            return not any(r.search(path) or r.search(unquote(path)) for r in denies)
        maps = deque()
        for line in lines:
            if line.lower().startswith("sitemap:"):
                try:
                    maps.appendleft(normalized(line.split(":", 1)[1].strip(), root))
                except ValueError as e:
                    errors.append({"url": robot_url, "error": str(e)})
        if not maps:
            maps.append(urljoin(root, "sitemap.xml"))
        seen_maps, pages = set(), {site: None}
        while maps and len(seen_maps) < 20 and len(pages) <= limit:
            u = maps.popleft()
            if u in seen_maps:
                continue
            seen_maps.add(u)
            if origin(u) != scope or not allowed(u):
                errors.append({"url": u, "error": "sitemap outside scope or blocked"})
                continue
            result = get(u, "sitemap")
            if result is None:
                continue
            if result[0] != 200:
                errors.append({"url": u, "error": "sitemap HTTP " + str(result[0])})
                continue
            try:
                if b"<!DOCTYPE" in result[2].upper() or b"<!ENTITY" in result[2].upper():
                    raise ValueError("XML declarations refused")
                xml = ET.fromstring(result[2])
                kind = xml.tag.split("}")[-1]
                if kind not in ("sitemapindex", "urlset"):
                    raise ValueError("Not a sitemap")
                for child in xml:
                    loc = next((x.text for x in child if x.tag.split("}")[-1] == "loc"), None)
                    if not loc:
                        continue
                    target = normalized(loc.strip(), root)
                    if origin(target) != scope or urlsplit(target).query:
                        errors.append({"url": target, "error": "outside scope or query URL skipped"})
                        continue
                    if kind == "sitemapindex":
                        if len(maps) < 1000:
                            maps.append(target)
                        else:
                            errors.append({"url": target, "error": "sitemap queue limit"})
                            break
                    else:
                        pages[target] = None
                        if len(pages) > limit:
                            break
            except (ET.ParseError, ValueError) as e:
                errors.append({"url": u, "error": str(e)})
        if maps or len(pages) > limit:
            errors.append({"url": root, "error": "crawl budget reached; coverage partial"})
        for u in list(pages)[:limit]:
            if not allowed(u):
                issue(u, "ROBOTS_BLOCKED", "Not fetched")
                errors.append({"url": u, "error": "robots blocked; coverage partial"})
                continue
            result = get(u, "page")
            if result is None:
                continue
            status, headers, body = result
            row = {"url": u, "status": status, "robotsAllowed": True}
            observations.append(row)
            if status != 200:
                issue(u, "HTTP_STATUS", str(status))
                if 300 <= status < 400 or status == 429 or status >= 500:
                    errors.append({"url": u, "error": "redirect, throttling or server failure; content not verified"})
                continue
            if "text/html" not in headers.get("content-type", "").lower():
                errors.append({"url": u, "error": "non-HTML response; metadata not verified"})
                continue
            head = Head()
            # Do not report absent metadata when the document cannot be decoded reliably.
            try:
                match = re.search(r"charset\s*=\s*[\"\']?([\w.-]+)", headers.get("content-type", ""), re.I)
                html = body.decode(match.group(1) if match else "utf-8-sig")
            except (UnicodeError, LookupError) as e:
                errors.append({"url": u, "error": "HTML decoding failed: " + str(e)})
                continue
            head.feed(html)
            head.close()
            row["title"] = " ".join("".join(head.title).split())
            row["canonical"] = head.canonicals[0] if len(head.canonicals) == 1 else None
            row["hreflang"] = head.alternates
            directives = ",".join(head.robots + [headers.get("x-robots-tag", "")]).lower().replace(",", " ").split()
            row["indexable"] = not any(x in directives for x in ("noindex", "none"))
            if not row["title"]:
                issue(u, "EMPTY_TITLE", "Static HTML")
            if len(head.canonicals) != 1 or not row["canonical"]:
                issue(u, "CANONICAL_COUNT", str(len(head.canonicals)))
            if head.duplicate_language:
                issue(u, "DUPLICATE_HREFLANG", "Static HTML")
            if not row["indexable"]:
                issue(u, "NOINDEX", "Observed directive; not actual search index status")
        return report()
    finally:
        db.close()

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("site")
    p.add_argument("--database", required=True)
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--delay", type=float, default=1.0)
    p.add_argument("--allow-loopback", action="store_true", help="Local HTTP integration tests only")
    args = p.parse_args()
    result = crawl(args.site, args.database, args.limit, args.delay, args.allow_loopback)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["complete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
