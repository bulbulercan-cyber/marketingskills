"""Run real HTTP collection and deterministic Node audit as one fail-closed command."""
import argparse
import json
import subprocess
from pathlib import Path
from crawl import crawl


def assess(collection):
    report = {"collection": collection, "audit": None, "errors": []}
    if not collection["observations"]:
        return {**report, "status": "incomplete", "exitCode": 2}
    program = 'import {audit} from "./core.mjs";import {readFileSync} from "node:fs";console.log(JSON.stringify(audit(JSON.parse(readFileSync(0,"utf8")))));'
    try:
        result = subprocess.run(["node", "--input-type=module", "-e", program], cwd=Path(__file__).resolve().parent,
                                input=json.dumps(collection["observations"]), text=True, capture_output=True, timeout=30, check=True)
        report["audit"] = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        report["errors"].append(str(e))
        return {**report, "status": "incomplete", "exitCode": 2}
    findings = report["audit"]["findings"]
    if not collection["complete"] or any(f["severity"] == "unknown" for f in findings):
        return {**report, "status": "incomplete", "exitCode": 2}
    # Any observed issue (including collector-only findings) prevents a clean result.
    if findings or collection["findings"]:
        return {**report, "status": "findings", "exitCode": 3}
    return {**report, "status": "no-findings-in-scope", "exitCode": 0}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("site")
    p.add_argument("--database", required=True)
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--delay", type=float, default=1.0)
    args = p.parse_args()
    result = assess(crawl(args.site, args.database, args.limit, args.delay))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result["exitCode"]


if __name__ == "__main__":
    raise SystemExit(main())
