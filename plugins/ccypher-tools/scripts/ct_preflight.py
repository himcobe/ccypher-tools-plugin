#!/usr/bin/env python3
"""
ct_preflight.py -- Capability check for the ccypher-tools plugin.

Wraps ct_env.describe() and turns repo/backend availability into a verdict
(ready | partial | blocked) plus ordered recommendations, same contract as
the hackingtool plugin's preflight. Run once per session before using
ct_run.py.

Output: JSON on stdout. Always exit 0.
"""

import json
import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import ct_env  # noqa: E402


def _recommendations(env: dict) -> list[dict]:
    recs = []

    if env["host"] != "windows":
        recs.append({
            "priority": "info",
            "action": "This plugin's backend routing (native/wsl/native-elevated) assumes Windows.",
            "why": f"Detected host: {env['host']}. bb-tools/ccypher-watch tools marked 'native' would "
                  "just run directly here; anything marked 'wsl' or 'native-elevated' needs adaptation.",
        })

    if not env["wsl_available"]:
        recs.append({
            "priority": "high",
            "action": "Install/enable WSL (`wsl --install -d Ubuntu`)",
            "why": "Pentest-tools and several ccypher-watch scripts (external monitoring venv, dig-dependent "
                  "tools like subdomain_takeover.py) only run under WSL on this setup.",
        })

    py = env["native_python"]
    if not py["found"]:
        recs.append({"priority": "critical", "action": "Install Python natively (winget install Python.Python.3.12)",
                    "why": "bb-tools and most of ccypher-watch's native-side tools need real native Python."})
    elif py["is_store_stub"]:
        recs.append({
            "priority": "critical",
            "action": "Replace the Windows Store python.exe alias with a real install",
            "why": f"`python` on PATH resolves to {py['path']}, a Windows Store app-execution-alias stub "
                  "that silently no-ops instead of running code.",
        })

    if not env["pwsh_available"]:
        recs.append({"priority": "medium", "action": "Install PowerShell 7 (`winget install Microsoft.PowerShell`)",
                    "why": "ccypher_watch.pc_check needs pwsh or Windows PowerShell."})

    for repo_name, info in env["repos"].items():
        if not info["found"]:
            recs.append({
                "priority": "critical",
                "action": f"Locate the '{repo_name}' repo (set {ct_env.REPO_SPECS[repo_name]['env_var']})",
                "why": f"Not found at any known candidate path. Rejected: "
                      f"{json.dumps(info['rejected_candidates'])}",
            })

    return recs


def _verdict(recs: list[dict]) -> str:
    if any(r["priority"] == "critical" for r in recs):
        return "blocked"
    if any(r["priority"] in ("high", "medium") for r in recs):
        return "partial"
    return "ready"


def _summary(env: dict, verdict: str, recs: list[dict]) -> str:
    found_repos = [name for name, info in env["repos"].items() if info["found"]]
    head = {
        "ready": f"Ready -- {len(found_repos)}/3 repos resolved, WSL={'yes' if env['wsl_available'] else 'no'}.",
        "partial": f"Partial -- {len(found_repos)}/3 repos resolved. Some tool categories limited.",
        "blocked": f"Blocked -- {len(found_repos)}/3 repos resolved. Fix critical items before using ct_run.py.",
    }[verdict]
    if not recs:
        return head
    bullets = "\n".join(f"  [{r['priority']}] {r['action']} -- {r['why']}" for r in recs)
    return f"{head}\nSetup:\n{bullets}"


def main() -> int:
    env = ct_env.describe()
    recs = _recommendations(env)
    verdict = _verdict(recs)
    json.dump({
        "env": env,
        "verdict": verdict,
        "recommendations": recs,
        "summary_for_user": _summary(env, verdict, recs),
    }, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
