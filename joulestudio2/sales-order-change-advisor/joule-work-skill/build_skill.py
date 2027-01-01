"""Make the zip that you upload to Joule Work Desktop.

    python joule-work-skill/build_skill.py

The skill uses the same Python files as the advisor. They are kept only in
assets/change-advisor/app, and this script copies them into the zip.
"""
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAME = "sales-order-change-advisor"
APP = HERE.parent / "assets" / "change-advisor" / "app"
SHARED = ["load.py", "compare.py", "rules.py", "report.py", "review_rules.json"]
OWN = ["SKILL.md", "references/without-python.md", "scripts/advise.py"]


def build(folder):
    sources = {name: HERE / NAME / name for name in OWN}
    sources.update({f"scripts/{name}": APP / name for name in SHARED})
    Path(folder).mkdir(parents=True, exist_ok=True)
    target = Path(folder) / f"{NAME}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as file:
        for name, source in sources.items():
            # read_text turns Windows line endings into plain ones
            file.writestr(f"{NAME}/{name}", source.read_text(encoding="utf-8"))
    return target


if __name__ == "__main__":
    print(f"Skill saved to {build(HERE.parent / 'build')}")
