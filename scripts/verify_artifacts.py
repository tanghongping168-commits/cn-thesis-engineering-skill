"""Verify the release against actual files, current contracts and the original thesis snapshot."""
from pathlib import Path
from zipfile import ZipFile
import json
import os
import re
import subprocess
import sys

from thesis_core import __version__
from thesis_core.contracts import PREFIXES, PROJECT_SCHEMA, SCHOOL_SCHEMA, schema
from thesis_core.storage import now, read_config, sha256, write_json

def main():
    root = Path(__file__).resolve().parents[1]
    skill = root / "skills/cn-thesis-engineering"
    problems = []
    checks = {}
    for path in [skill / "SKILL.md", *skill.glob("references/*.md")]:
        for target in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
            if "://" not in target and not (path.parent / target.split("#")[0]).resolve().exists():
                problems.append(f"Broken skill link: {path.name}: {target}")
    yaml = read_config(skill / "agents/openai.yaml")
    short = yaml["interface"]["short_description"]
    if not 25 <= len(short) <= 64 or "$cn-thesis-engineering" not in yaml["interface"]["default_prompt"]:
        problems.append("Invalid skill UI metadata")
    contracts = {**{kind: schema(kind) for kind in PREFIXES}, "project": PROJECT_SCHEMA, "school-profile": SCHOOL_SCHEMA}
    for kind, expected in contracts.items():
        if read_config(skill / f"assets/schemas/{kind}.schema.json") != expected:
            problems.append("Schema drift: " + kind)
    checks["schema_count"] = len(contracts)
    zip_path = root / f"dist/cn-thesis-engineering-skill-{__version__}.zip"
    with ZipFile(zip_path) as archive:
        manifest = json.loads(archive.read("cn-thesis-engineering/FILE_MANIFEST.json"))
        import hashlib
        for name, expected in manifest.items():
            if hashlib.sha256(archive.read(name)).hexdigest() != expected:
                problems.append("ZIP content mismatch: " + name)
        if any(".venv" in name or ".egg-info" in name or "__pycache__" in name for name in archive.namelist()):
            problems.append("Development artifacts in skill ZIP")
        checks["skill_zip_files"] = len(archive.namelist())
    wheel = root / f"dist/cn_thesis_engineering-{__version__}-py3-none-any.whl"
    with ZipFile(wheel) as archive:
        for path in (skill / "scripts/thesis_core").glob("*"):
            if path.is_file() and path.suffix in {".py", ".ps1", ".csl"}:
                if archive.read("thesis_core/" + path.name) != path.read_bytes():
                    problems.append("Stale wheel module: " + path.name)
        checks["wheel_modules_match_current_source"] = not any("wheel" in p.lower() for p in problems)
        if not any(name.endswith("/search-upstream-license.md") for name in archive.namelist()):
            problems.append("PyAlex license missing from wheel")
    source = root / f"dist/cn-thesis-engineering-source-{__version__}.zip"
    with ZipFile(source) as archive:
        names = archive.namelist()
        if any(".venv" in name or "evals/workspaces" in name or ".egg-info" in name for name in names):
            problems.append("Excluded files in source release")
        checks["source_zip_files"] = len(names)
    original_root = root.parent
    snapshot_path = original_root / "workspace/skill_development_research_2026-10-10/project_snapshot.json"
    if snapshot_path.exists():
        baseline = read_config(snapshot_path)["file_sha256"]
        changed = [name for name, digest in baseline.items() if not (original_root / name).is_file() or sha256(original_root / name) != digest]
        preservation = {"checked_at": now(), "checked_files": len(baseline), "changed": changed, "status": "fail" if changed else "pass"}
        checks["original_thesis_files_unchanged"] = preservation
        if changed:
            problems.append("Original protected files changed")
    else:
        checks["original_thesis_files_unchanged"] = "baseline not shipped with portable release"
    clean = root / "build/clean-environment/Scripts/python.exe"
    if clean.exists():
        workspace = root / "build/clean-workspace"
        env = {**os.environ, "PYTHONPATH": str(wheel), "PYTHONUTF8": "1"}
        result = subprocess.run([str(clean), "-m", "thesis_core.cli", "--project", str(workspace), "audit", "--scope", "evidence"],
                                env=env, capture_output=True, text=True, encoding="utf-8")
        checks["clean_environment_empty_audit_exit"] = result.returncode
        if result.returncode != 1 or "empty-sources" not in result.stdout:
            problems.append("Clean environment audit contract failed")
        help_result = subprocess.run([str(clean), "-m", "thesis_core.cli", "--help"], env=env, capture_output=True)
        checks["clean_environment_cli_help"] = help_result.returncode
        if help_result.returncode or b"literature-search" not in help_result.stdout:
            problems.append("Clean environment upgrade CLI not available")
    report = {"checked_at": now(), "status": "fail" if problems else "pass", "checks": checks, "problems": problems,
              "release_sha256": {p.name: sha256(p) for p in [zip_path, wheel, source]}}
    write_json(root / f"evals/results/artifact-verification-{__version__}.json", report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(bool(problems))

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
