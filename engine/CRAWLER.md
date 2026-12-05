# Real HTTP crawler — v0.2

Python 3.10+, no third-party dependencies. Reads robots.txt and same-origin XML sitemaps, issues bounded GET requests and writes a SQLite evidence row per attempt. Static HTML title, canonical, hreflang and robots directives are extracted. Response hashes identify received bytes, not factual truth. No website writes.

```sh
python engine/crawl.py https://satisofisi.com --database evidence.sqlite --limit 20 --delay 1 > report.json
cd engine && python -m unittest -v test_crawl
```

Exit 2 means incomplete collection; exit 0 means collection completed within the stated scope, not that the site is healthy or indexed. Robots restrictions are interpreted conservatively across user-agent groups; redirects are not followed. No browser rendering, HTTP Link hreflang, gzip sitemaps, exhaustive crawl, scheduler or external index verification. Keep databases outside Git; they contain URLs and IP addresses. The loopback switch is for controlled HTTP integration tests only. This is a separate collector; the previous JS audit accepts the report's observations array, but automatic integration is not yet implemented.

## Executed validation, 2026-12-05

Six Python integration tests passed in 6.080 seconds in the local runtime, using real TCP HTTP requests to a controlled local server and actual SQLite writes, with no mocked network function. This is not production-site validation. A real attempt to fetch satisofisi.com/robots.txt failed at DNS resolution; the collector recorded the error in SQLite, returned complete=false, zero page observations and exit 2. No external website crawl success or marketing impact is claimed.
