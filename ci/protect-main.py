#!/usr/bin/env python3
"""Preview main protection; only --apply changes an unprotected branch."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="GitHub owner/repository")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", args.repo):
        parser.error("--repo must be owner/repository")
    config = Path(__file__).resolve().parents[1] / ".github/main-protection.json"
    desired = json.loads(config.read_text())
    branch = json.loads(subprocess.check_output(
        ["gh", "api", f"repos/{args.repo}/branches/main"], text=True))
    print(json.dumps({"repository": args.repo, "protected": branch["protected"],
                      "mode": "apply" if args.apply else "preview",
                      "desired": desired}, indent=2))
    if not args.apply:
        return 0
    if branch["protected"]:
        print("Existing protection is preserved; review its settings separately.", file=sys.stderr)
        return 1
    subprocess.run(["gh", "api", "--method", "PUT",
                    f"repos/{args.repo}/branches/main/protection",
                    "--input", str(config)], check=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
