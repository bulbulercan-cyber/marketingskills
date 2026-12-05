# Browser DOM observation
Optional Python Playwright (tested version 1.57.0) and Chromium. Install in an isolated worker; do not run with browser credentials or unrestricted internal-network access. HTTP requests are fulfilled via the existing IP-pinned fetch, a dead-end browser proxy, conservative robots checks, same-origin GET restrictions, no redirects and a strict request budget. WebSockets and service workers are blocked. Only explicitly trusted targets. This is not a general-purpose security sandbox. Browser results may be incomplete because external resources are intentionally blocked.
```sh
python -m pip install playwright==1.57.0
python -m playwright install chromium
python engine/render.py https://example.com --max-requests 20
```
The tool compares static title, canonical, hreflang and robots with the rendered DOM. It does not claim Googlebot parity, core web vitals or index status. Third-party scripts are not executed. Local Chromium can be selected with CHROMIUM_PATH. The script has no browser login, cookies from a user's session, or publication capability.
