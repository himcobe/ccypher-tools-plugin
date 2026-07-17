#!/usr/bin/env python3
"""
ct_search.py -- Query data/tools.json.

Filters are ANDed:
  --q TEXT          substring match on id + title + description + tags
  --category NAME   bug_bounty | homelab | monitoring
  --tag TAG         exact tag match (case-insensitive)
  --repo NAME       bb-tools | pentest-tools | ccypher-watch
  --backend NAME    native | wsl | native-elevated | native-powershell
  --capability K    capability key that must be true
  --no-capability K capability key that must be false/absent
  --limit N         cap results (default 50)

Output: JSON array of tool records.
"""

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "tools.json"


def load() -> list[dict]:
    if not DATA_PATH.exists():
        sys.exit(json.dumps({"error": f"tools.json missing at {DATA_PATH}"}))
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))["tools"]


def match(t: dict, q, category, tag, repo, backend, capability, no_capability) -> bool:
    if q:
        blob = " ".join([t.get("id", ""), t.get("title", ""), t.get("description", ""),
                         " ".join(t.get("tags") or [])]).lower()
        if q.lower() not in blob:
            return False
    if category and t.get("category") != category:
        return False
    if tag and tag.lower() not in [x.lower() for x in (t.get("tags") or [])]:
        return False
    if repo and t.get("repo") != repo:
        return False
    if backend and t.get("backend") != backend:
        return False
    caps = t.get("capabilities") or {}
    for k in capability:
        if not caps.get(k):
            return False
    for k in no_capability:
        if caps.get(k):
            return False
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--q", default=None)
    ap.add_argument("--category", default=None, choices=["bug_bounty", "homelab", "monitoring"])
    ap.add_argument("--tag", default=None)
    ap.add_argument("--repo", default=None, choices=["bb-tools", "pentest-tools", "ccypher-watch"])
    ap.add_argument("--backend", default=None,
                   choices=["native", "wsl", "native-elevated", "native-powershell"])
    ap.add_argument("--capability", action="append", default=[])
    ap.add_argument("--no-capability", action="append", default=[], dest="no_capability")
    ap.add_argument("--limit", type=int, default=50)
    args = ap.parse_args()

    tools = load()
    matches = [t for t in tools if match(t, args.q, args.category, args.tag, args.repo,
                                         args.backend, args.capability, args.no_capability)]
    matches = matches[: args.limit]
    print(json.dumps({"count": len(matches), "tools": matches}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
