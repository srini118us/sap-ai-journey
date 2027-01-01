"""Compare two snapshot files of one sales order and print the report.

    python advise.py before.json now.json --out report.md

It uses only Python's standard library, reads the two files and writes the
report. It doesn't connect to anything. The check code is calculated from the
report text, so a report that was changed or made up won't match its code.
"""
import argparse
import hashlib
import sys

from compare import compare
from load import validate
from report import build_report, to_markdown
from rules import find_flags, load_settings


def check_code(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def advise(before_path, after_path):
    checked = validate(before_path, after_path)
    if checked["problems"]:
        text = to_markdown(build_report(checked))
    else:
        changes = compare(checked["before"], checked["after"])
        flags = find_flags(changes, checked["after"], load_settings())
        text = to_markdown(build_report(checked, changes, flags))
    return f"{text}\nCheck code: {check_code(text)}\n"


def main():
    parser = argparse.ArgumentParser(description="Compare two snapshots of one sales order.")
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("--out", required=True, help="file for the report")
    options = parser.parse_args()
    result = advise(options.before, options.after)
    with open(options.out, "w", encoding="utf-8", newline="\n") as file:
        file.write(result)
    sys.stdout.reconfigure(encoding="utf-8")
    print(result, end="")


if __name__ == "__main__":
    main()
