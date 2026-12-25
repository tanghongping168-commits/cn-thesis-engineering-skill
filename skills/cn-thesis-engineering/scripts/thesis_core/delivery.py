"""Local, explicit delivery packages with hashes and draft/readiness labels."""
from __future__ import annotations

from zipfile import ZipFile, ZIP_DEFLATED

from .audit import audit
from .storage import ThesisError, now, sha256, write_json

def deliver(project, output="output/delivery.zip", *, draft=False):
    report = audit(project, "all")
    if not report["submission_ready"] and not draft:
        raise ThesisError("Submission gates failed; resolve findings or explicitly request a draft package", 1)
    destination = project.path(output)
    if destination.exists():
        raise ThesisError("Delivery package already exists; choose a new versioned filename")
    write_json(project.path("reviews/delivery-audit.json"), report)
    files = [project.config_path, project.path(project.config.get("school_profile", "requirements/school-profile.yaml"))]
    for folder in ["manuscript", "evidence", "analysis/scripts", "analysis/runs", "data/processed", "figures", "reviews"]:
        files += [p for p in project.path(folder).rglob("*") if p.is_file() and ".venv" not in p.parts]
    from .storage import read_config
    build = project.path("state/build-manifest.json")
    if build.exists():
        files.append(build)
        files += [project.path(name) for name in read_config(build)["outputs"] if project.path(name).is_file()]
    bib = project.path("sources/bibliography.bib")
    if bib.exists():
        files.append(bib)
    snapshot = {project.relative(p): sha256(p) for p in files}
    manifest = {"packaged_at": now(), "status": "draft" if not report["submission_ready"] else "reviewed",
                "submission_ready": report["submission_ready"], "files": snapshot,
                "excluded": ["sources/originals", "data/raw", "credentials", "unlisted files"],
                "reproduction_note": "Original/private evidence is retained in the project and shared separately only when appropriate"}
    destination.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(destination, "x", compression=ZIP_DEFLATED) as archive:
        for name in sorted(snapshot):
            archive.write(project.path(name), name)
        from .storage import canonical
        archive.writestr("DELIVERY_MANIFEST.json", canonical(manifest))
    write_json(destination.with_suffix(".manifest.json"), {**manifest, "zip_sha256": sha256(destination)})
    return {"status": manifest["status"], "submission_ready": manifest["submission_ready"],
            "path": project.relative(destination), "sha256": sha256(destination), "files": len(snapshot)}
