"""Reproducible file selection, hashes and portable skill ZIP; no research/user originals."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import json
import hashlib
import sys

def main():
    root = Path(__file__).resolve().parents[1]
    skill = root / "skills/cn-thesis-engineering"
    sys.path.insert(0, str(skill / "scripts"))
    from thesis_core import __version__

    output = root / f"dist/cn-thesis-engineering-skill-{__version__}.zip"
    output.parent.mkdir(exist_ok=True)
    sources = [(p, "cn-thesis-engineering/" + p.relative_to(skill).as_posix()) for p in skill.rglob("*")
               if p.is_file() and "__pycache__" not in p.parts and not any(part.endswith(".egg-info") for part in p.parts) and p.suffix != ".pyc"]
    sources += [(root / name, "cn-thesis-engineering/" + name) for name in ["LICENSE", "THIRD_PARTY_NOTICES.md"]]
    hashes = {name: hashlib.sha256(path.read_bytes()).hexdigest() for path, name in sources}
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for path, name in sorted(sources, key=lambda item: item[1]):
            info = ZipInfo(name, date_time=(2026, 10, 10, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            archive.writestr(info, path.read_bytes())
        info = ZipInfo("cn-thesis-engineering/FILE_MANIFEST.json", date_time=(2026, 10, 10, 0, 0, 0))
        archive.writestr(info, json.dumps(hashes, ensure_ascii=False, sort_keys=True, indent=2))
    report = {"path": str(output), "sha256": hashlib.sha256(output.read_bytes()).hexdigest(), "files": hashes,
              "excludes": ["virtual environments", "upstream snapshots", "user thesis", "research originals", "evaluation workspaces"]}
    (root / f"dist/release-manifest-{__version__}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    selected = [(root / name, name) for name in ["README.md", "LICENSE", "THIRD_PARTY_NOTICES.md", "pyproject.toml", "uv.lock"]]
    selected += [(p, p.relative_to(root).as_posix()) for p in (root / "evals").glob("*.py")]
    for folder in ["skills", "tests", "scripts", "docs", "examples", "evals/cases", "evals/rubrics"]:
        selected += [(p, p.relative_to(root).as_posix()) for p in (root / folder).rglob("*")
                     if p.is_file() and p.name != "artifact-verification.json" and "__pycache__" not in p.parts and not any(part.endswith(".egg-info") for part in p.parts) and p.suffix != ".pyc"]
    with ZipFile(root / f"dist/cn-thesis-engineering-source-{__version__}.zip", "w", compression=ZIP_DEFLATED) as archive:
        for path, name in sorted(selected, key=lambda item: item[1]):
            info = ZipInfo("cn-thesis-engineering/" + name, date_time=(2026, 10, 10, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            archive.writestr(info, path.read_bytes())
    print(json.dumps({k: v for k, v in report.items() if k != "files"}, ensure_ascii=False))

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
