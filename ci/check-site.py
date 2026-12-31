#!/usr/bin/env python3
"""Check both demo applications and the public article API over verified HTTPS."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

MAX_BODY = 1024 * 1024
REPORT_PATH = Path(__file__).resolve().parents[1] / "state/site-probe.json"


def site_url(value, allow_http=False):
    parsed = urlsplit(value)
    schemes = {"https", "http"} if allow_http else {"https"}
    if (parsed.scheme not in schemes or not parsed.netloc or parsed.username
            or parsed.password or parsed.query or parsed.fragment):
        raise ValueError("Site URLs require HTTPS and must not contain credentials, queries or fragments")
    return value.rstrip("/")


def probe(url, kind, timeout=15, allow_http=False):
    check = {"name": kind, "url": url, "ok": False}
    try:
        request = Request(url, headers={"User-Agent": "ArchForgeDemo-monitor/1.0"})
        with urlopen(request, timeout=timeout) as response:
            check["status"] = response.status
            if response.status != 200:
                raise ValueError(f"Expected HTTP 200, received {response.status}")
            if not allow_http and urlsplit(response.geturl()).scheme != "https":
                raise ValueError("Redirect downgraded HTTPS")
            body = response.read(MAX_BODY + 1)
        if len(body) > MAX_BODY:
            raise ValueError("Response exceeds the 1 MiB probe limit")
        text = body.decode("utf-8")
        if kind == "article-api":
            payload = json.loads(text)
            if not isinstance(payload, dict) or payload.get("code") != 0:
                raise ValueError("Article API did not return success")
            data = payload.get("data")
            if not isinstance(data, dict) or not isinstance(data.get("list"), list) or not data["list"]:
                raise ValueError("Article API did not return seeded articles")
        else:
            marker = "root" if kind == "web" else "app"
            if not re.search(r'<html\b', text, re.IGNORECASE) or not re.search(
                    r'id\s*=\s*[\"\x27]' + marker + r'[\"\x27]', text):
                raise ValueError("Application HTML entry is missing")
            if "演示站正在重建" in text or "demo is being rebuilt" in text.lower():
                raise ValueError("Maintenance page was returned")
        check["ok"] = True
    except HTTPError as error:
        check.update(status=error.code, error=f"HTTP {error.code}")
        error.close()
    except (URLError, TimeoutError, OSError, ValueError, UnicodeError) as error:
        check["error"] = str(error)
    return check


def check_sites(web, admin, timeout=15, allow_http=False):
    web = site_url(web, allow_http)
    admin = site_url(admin, allow_http)
    checks = [probe(web + "/zh", "web", timeout, allow_http),
              probe(admin + "/", "admin", timeout, allow_http),
              probe(web + "/api/proxy/web/articles?pageSize=1", "article-api", timeout, allow_http)]
    return {"checked_at": datetime.now(timezone.utc).isoformat(),
            "ok": all(check["ok"] for check in checks), "checks": checks}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web-url", default="https://demo.lesofn.com")
    parser.add_argument("--admin-url", default="https://admin-demo.lesofn.com")
    parser.add_argument("--timeout", type=float, default=15)
    parser.add_argument("--output", choices=["state/site-probe.json"],
                        help="Write the report to this repository's fixed state/site-probe.json")
    parser.add_argument("--allow-http", action="store_true", help="Local test servers only")
    args = parser.parse_args(argv)
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    try:
        report = check_sites(args.web_url, args.admin_url, args.timeout, args.allow_http)
    except ValueError as error:
        parser.error(str(error))
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(text)
    print(text, end="")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
