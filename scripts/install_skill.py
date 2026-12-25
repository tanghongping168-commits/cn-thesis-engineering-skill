"""Install the local skill without overwriting an existing installation."""
import argparse
from pathlib import Path
import shutil
import sys

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    source = Path(__file__).resolve().parents[1] / "skills/cn-thesis-engineering"
    destination = args.destination.resolve()
    if destination.exists():
        parser.error("Destination exists; preserve and compare the current installation first")
    if source == destination or destination.is_relative_to(source):
        parser.error("Destination must be outside the source skill")
    if args.dry_run:
        print(f"Would install {source} -> {destination}")
        return 0
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.egg-info"))
    repository = source.parents[1]
    for name in ["LICENSE", "THIRD_PARTY_NOTICES.md"]:
        shutil.copy2(repository / name, destination / name)
    print(f"Installed {destination}")
    return 0

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
