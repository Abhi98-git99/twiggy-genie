"""Print the project's progress bar and state.

python scripts/status.py            once
python scripts/status.py --watch    refresh every 10 seconds until Ctrl+C
"""

import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIVE = "https://twiggy-genie-sygr.onrender.com"


def bar(percent: int, width: int = 24) -> str:
    filled = round(width * percent / 100)
    return "#" * filled + "-" * (width - filled)


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def live() -> str:
    try:
        with urllib.request.urlopen(f"{LIVE}/api/health", timeout=90) as response:
            return "up, commit " + json.load(response)["commit"]
    except Exception as error:
        return f"not answering ({type(error).__name__})"


def main() -> None:
    text = (ROOT / "docs" / "PROGRESS.md").read_text(encoding="utf-8")
    table = text.split("<!-- status:start -->")[1].split("<!-- status:end -->")[0]
    rows = re.findall(r"^\| (\d[^|]*?) \| (\d+) \| ([^|]*?) ?\|$", table, re.M)
    total = round(sum(int(p) for _, p, _ in rows) / len(rows))
    complete = sum(p == "100" for _, p, _ in rows)
    print()
    for name, percent, note in rows:
        print(f"{name:<30} [{bar(int(percent), 16)}] {percent:>3}%  {note}")
    print(f"\n{'TOTAL':<30} [{bar(total)}] {total}%  {complete} of {len(rows)} items complete")
    print(f"\nLast commit : {git('log', '-1', '--format=%h %s')}")
    print(f"Uncommitted : {len(git('status', '--short').splitlines())} files")
    print(f"Live site   : {LIVE} ({live()})")


def watch(seconds: int = 10) -> None:
    try:
        while True:
            print("\033[2J\033[H", end="")  # clear the terminal
            main()
            print(f"\nUpdated {time.strftime('%H:%M:%S')}. Ctrl+C to stop.", flush=True)
            time.sleep(seconds)
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    watch() if "--watch" in sys.argv else main()
