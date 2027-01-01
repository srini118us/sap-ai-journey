"""The command you type:

    python run.py before.json after.json --out reports

It writes report.md and report.json into the --out folder, replacing any
earlier ones there. It only reads the two snapshots.
"""
import argparse
import sys
from pathlib import Path

from graph import run_advisor
from report import to_json, to_markdown


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Compare two snapshots of one sales order.")
    parser.add_argument("before", help="the earlier snapshot file")
    parser.add_argument("after", help="the later snapshot file")
    parser.add_argument("--out", default="reports", help="folder for the report (default: reports)")
    options = parser.parse_args(arguments)

    try:
        report = run_advisor(options.before, options.after)
        folder = Path(options.out)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "report.md").write_text(to_markdown(report), encoding="utf-8")
        (folder / "report.json").write_text(to_json(report), encoding="utf-8")
    except (OSError, ValueError) as error:  # bad limits file, or a folder we can't write to
        print(f"The advisor could not finish: {error}")
        return 2

    if report["status"] == "compared":
        count = len(report["flags"])
        print(f"Comparison finished: {count} review flag{'' if count == 1 else 's'}.")
    elif report["status"] == "no saved change":
        print("No saved change between the two snapshots.")
    else:
        print("Comparison stopped. The report says why.")
    print(f"Report: {folder / 'report.md'}")
    return 1 if report["status"] == "refused" else 0


if __name__ == "__main__":
    sys.exit(main())
