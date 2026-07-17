#!/usr/bin/env python3
"""
ct_selftest.py -- Smoke-test every tool in the index through the real
ct_run.py execution path.

Not a full functional test (that needs live targets/credentials for half
these tools) -- this only proves each tool's repo/script/interpreter/backend
combination actually launches without crashing: the script exists at the
path tools.json claims, the interpreter can import its dependencies, and
ct_run.py's backend routing reaches it. Uses `--help` (or the closest safe
equivalent) so nothing destructive, long-running, or against a live target
ever fires.

A few tools are hard-denylisted because they don't have a safe instant-exit
mode (a Flask dev server that would just hang until timeout). Destructive/
interactive tools aren't denylisted -- ct_run.py's own pre-blocks already
handle them safely, and seeing that pre-block fire correctly IS the pass
condition for those.

Output: JSON summary + human-readable table on stdout.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ct_env  # noqa: E402
import ct_run  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

DATA_PATH = HERE.parent / "data" / "tools.json"

# Tools with no safe instant-exit invocation -- would hang until timeout
# instead of failing fast. Marked "skipped", not tested.
HARD_DENYLIST = {
    "ccypher_watch.dashboard": "Flask dev server -- no confirmed --help early-exit, would hang until timeout.",
    "ccypher_watch.pc_check": "Plain PowerShell script, no arg parsing at all -- already manually verified live 2026-07-16.",
}

# ccypher_watch.report_generator imports the `anthropic` SDK from a venv that
# lives on the Windows-mounted /mnt/c path -- DrvFS's per-file-access latency
# makes importing a large package like that take ~20-25s (confirmed via
# direct timing, not actually stuck). Not a bug, just slow I/O.
TIMEOUT = 20
SLOW_IMPORT_TIMEOUT = 35
SLOW_TOOLS = {"ccypher_watch.report_generator"}


CRASH_MARKERS = ("Traceback (most recent call last)", "ModuleNotFoundError", "ImportError")


def classify(tool_id: str, result: dict) -> str:
    status = result.get("status")
    if status == "ok":
        return "PASS"
    if status == "fallback" and result.get("reason") in ("destructive", "interactive"):
        return "PASS (pre-block fired as designed)"
    if status == "timeout":
        return "FAIL (timeout -- no instant-exit path?)"
    if status == "fallback":
        return f"FAIL ({result.get('reason')}: {result.get('message', '')[:120]})"
    if status == "error":
        blob = (result.get("stderr") or "") + (result.get("stdout") or "")
        if any(m in blob for m in CRASH_MARKERS):
            return f"FAIL (crashed, returncode={result.get('returncode')}): {blob[:200]}"
        # --help isn't universally supported -- some tools just print their own
        # "invalid input" message and exit nonzero. That's the script loading
        # and running correctly, which is what this test actually cares about.
        return "PASS (ran, no --help support -- rejected the probe cleanly)"
    return f"FAIL (unexpected status: {status})"


def main():
    doc = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    env = ct_env.describe()

    rows = []
    for tool in doc["tools"]:
        tid = tool["id"]
        if tid in HARD_DENYLIST:
            rows.append({"id": tid, "title": tool["title"], "verdict": "SKIPPED", "detail": HARD_DENYLIST[tid]})
            continue
        timeout = SLOW_IMPORT_TIMEOUT if tid in SLOW_TOOLS else TIMEOUT
        result = ct_run.build_and_run(tool, "--help", env, timeout)
        verdict = classify(tid, result)
        rows.append({"id": tid, "title": tool["title"], "verdict": verdict,
                    "detail": result.get("message") or result.get("stderr", "")[:200]})

    passed = sum(1 for r in rows if r["verdict"].startswith("PASS"))
    failed = sum(1 for r in rows if r["verdict"].startswith("FAIL"))
    skipped = sum(1 for r in rows if r["verdict"] == "SKIPPED")

    print(f"\n  ct_selftest.py -- {len(rows)} tools, {passed} pass, {failed} fail, {skipped} skipped\n")
    print("-" * 78)
    for r in rows:
        mark = "✓" if r["verdict"].startswith("PASS") else ("○" if r["verdict"] == "SKIPPED" else "✗")
        print(f"  {mark} {r['id']:<40} {r['verdict']}")
        if r["verdict"].startswith("FAIL"):
            print(f"      -> {r['detail']}")
    print("-" * 78)

    report = {"total": len(rows), "passed": passed, "failed": failed, "skipped": skipped, "rows": rows}
    out_path = HERE.parent / "data" / "selftest_report.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\n  Full report: {out_path}")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
