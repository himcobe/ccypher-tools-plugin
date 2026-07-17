#!/usr/bin/env python3
"""
ct_run.py -- Execute a tool from the ccypher-tools index.

Each tool lives in one of three repos (bb-tools, Pentest-tools, ccypher-watch)
and needs a specific backend to run:
  - native            plain Windows Python, repo lives on disk natively
  - wsl                repo only exists in WSL, or the tool needs a WSL-only
                       binary (dig)
  - native-elevated    native Windows, but needs UAC elevation for the parts
                       that touch raw sockets/ARP (nmap MAC resolution)
  - native-powershell  pc_check.ps1

Philosophy (same as the hackingtool plugin this is modeled on): try first,
classify failure only after a real attempt, and tell the user exactly what
to do next rather than silently no-op'ing.

Output: JSON on stdout.
"""

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

HERE = Path(__file__).resolve().parent
DATA_PATH = HERE.parent / "data" / "tools.json"

sys.path.insert(0, str(HERE))
import ct_env  # noqa: E402

DEFAULT_TIMEOUT = 180

PERMISSION_PATTERNS = [
    re.compile(r"permission denied", re.I),
    re.compile(r"access is denied", re.I),
    re.compile(r"requires elevation", re.I),
    re.compile(r"must be run as administrator", re.I),
    re.compile(r"you need to be root", re.I),
    re.compile(r"requires root", re.I),
]
NOT_FOUND_PATTERNS = [
    re.compile(r"command not found", re.I),
    re.compile(r"is not recognized as an internal or external command", re.I),
    re.compile(r"No such file or directory", re.I),
]


def load_tools() -> dict:
    if not DATA_PATH.exists():
        print(json.dumps({"status": "error", "message": f"tools.json not found at {DATA_PATH}"}))
        sys.exit(2)
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


def find_tool(doc: dict, tool_id: str) -> dict | None:
    for t in doc["tools"]:
        if t["id"] == tool_id:
            return t
    return None


def classify_error(blob: str) -> str | None:
    if any(p.search(blob) for p in NOT_FOUND_PATTERNS):
        return "not_found"
    if any(p.search(blob) for p in PERMISSION_PATTERNS):
        return "permission_denied"
    return None


def _decode(b: bytes) -> str:
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("utf-8", errors="replace")


def run_subprocess(argv: list[str], timeout: int, label: str, cwd: str | None = None) -> dict:
    try:
        r = subprocess.run(argv, capture_output=True, timeout=timeout, cwd=cwd)
    except subprocess.TimeoutExpired as e:
        return {"status": "timeout", "backend": label, "argv": argv,
               "stdout": _decode(e.stdout or b""), "stderr": _decode(e.stderr or b""),
               "message": f"Timed out after {timeout}s"}
    except (FileNotFoundError, OSError) as e:
        return {"status": "error", "backend": label, "argv": argv, "message": str(e)}

    return {
        "status": "ok" if r.returncode == 0 else "error",
        "backend": label, "returncode": r.returncode, "argv": argv,
        "stdout": _decode(r.stdout), "stderr": _decode(r.stderr),
    }


def fallback(tool: dict, reason: str, hint: str) -> dict:
    return {"status": "fallback", "reason": reason, "tool": tool["id"], "title": tool["title"],
           "message": f"{hint}"}


def build_and_run(tool: dict, args_str: str, env: dict, timeout: int) -> dict:
    repo_name = tool["repo"]
    if repo_name not in ct_env.REPO_SPECS:
        return fallback(tool, "unknown_repo",
                        f"Tool references repo '{repo_name}', which isn't registered in ct_env.py's "
                        f"REPO_SPECS at all (known repos: {list(ct_env.REPO_SPECS)}). This is a "
                        f"tools.json/ct_env.py mismatch, not a missing folder -- fix one or the other.")

    repo_info = env["repos"].get(repo_name, {})
    if not repo_info.get("found"):
        return fallback(tool, "repo_not_found",
                        f"Could not locate the '{repo_name}' repo on disk. "
                        f"Rejected candidates: {json.dumps(repo_info.get('rejected_candidates', []))}. "
                        f"Set the {ct_env.REPO_SPECS[repo_name]['env_var']} environment variable to override.")

    repo_path = repo_info["path"]
    location = repo_info["location"]
    script = tool["script"]
    interpreter = tool["interpreter"]
    backend = tool["backend"]

    # Tokenize once, shell-style (handles quoted values with spaces, e.g.
    # --cookie "session=abc; foo=bar"). Re-quoted per-backend below as needed.
    arg_tokens = shlex.split(args_str) if args_str else []

    if backend == "native-powershell":
        pwsh = "pwsh" if _has("pwsh") else "powershell"
        argv = [pwsh, "-File", str(Path(repo_path) / script)] + arg_tokens
        return run_subprocess(argv, timeout, "native-powershell")

    if backend in ("native", "native-elevated"):
        if location != "windows":
            return fallback(tool, "wrong_location",
                            f"Tool is marked {backend} but its repo was only found in WSL "
                            f"({repo_path}). This usually means the Windows clone is missing.")
        full_script = str(Path(repo_path) / script)
        argv = [interpreter, full_script] + arg_tokens
        result = run_subprocess(argv, timeout, backend, cwd=repo_path)
        if backend == "native-elevated" and result["status"] == "error":
            blob = result.get("stdout", "") + result.get("stderr", "")
            if classify_error(blob) == "permission_denied":
                result["hint"] = ("This tool needs admin elevation (ARP/MAC resolution, raw sockets). "
                                  "Re-run Claude Code / this terminal as Administrator, or run the "
                                  "command yourself in an elevated PowerShell.")
        return result

    if backend == "wsl":
        # repo_path may be a WSL-native path (e.g. ~/Pentest-tools) or a Windows
        # path that's also reachable from WSL via /mnt/c/...
        if location == "windows":
            drive = repo_path[0].lower()
            wsl_path = "/mnt/" + drive + repo_path[2:].replace("\\", "/")
        else:
            wsl_path = repo_path

        # Some repos (ccypher-watch) run their WSL-side Python through a venv
        # instead of the system interpreter -- the system python3 is PEP-668
        # locked and won't have the project's deps (anthropic, stripe, ...)
        # installed. Prefer <repo>/venv/bin/python3 if one exists.
        rc, _ = ct_env._wsl_run(f"test -x {wsl_path}/venv/bin/python3")
        run_interpreter = f"{wsl_path}/venv/bin/python3" if rc == 0 else interpreter

        # wsl_path/script come from our own resolution (tools.json + repo
        # discovery), not external input -- left unquoted so `~` still
        # expands. arg_tokens are the untrusted part and get quoted.
        quoted_args = " ".join(shlex.quote(t) for t in arg_tokens)
        inner_cmd = f"cd {wsl_path} && {run_interpreter} {script}"
        if quoted_args:
            inner_cmd += f" {quoted_args}"
        argv = ["wsl", "-e", "bash", "-lc", inner_cmd]
        return run_subprocess(argv, timeout, "wsl")

    return {"status": "error", "message": f"unknown backend: {backend}"}


def _has(cmd: str) -> bool:
    import shutil
    return shutil.which(cmd) is not None


def main():
    ap = argparse.ArgumentParser(description="Execute a tool from the ccypher-tools index.")
    ap.add_argument("tool_id", help="Tool id, e.g. pentest_tools.ssti_deser_scan")
    ap.add_argument("--args", default="", help="Args appended to the tool's invocation")
    ap.add_argument("--force", action="store_true", help="Bypass the interactive-mode pre-block")
    ap.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    cli = ap.parse_args()

    doc = load_tools()
    tool = find_tool(doc, cli.tool_id)
    if not tool:
        print(json.dumps({"status": "error",
                          "message": f"tool not found: {cli.tool_id}. Use ct_search.py to discover ids."}, indent=2))
        sys.exit(2)

    caps = tool["capabilities"]
    if caps.get("interactive") and not cli.args and not cli.force:
        print(json.dumps(fallback(
            tool, "interactive",
            "This tool's no-args mode waits on stdin, which Claude can't answer through a "
            "captured pipe. Pass the value as an argument instead (see example_usage), or --force."
        ), indent=2))
        return

    if caps.get("destructive") and not cli.force:
        print(json.dumps(fallback(
            tool, "destructive",
            f"'{tool['title']}' is flagged destructive (own_lan_only={caps.get('own_lan_only')}). "
            "Confirm with the user before running, then pass --force."
        ), indent=2))
        return

    env = ct_env.describe()
    result = build_and_run(tool, cli.args, env, cli.timeout)
    result["tool"] = tool["id"]
    result["title"] = tool["title"]
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
