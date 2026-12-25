"""Explicit stage checkpoints, independent from scientific/submission verdicts."""
from .storage import ThesisError, now, read_config, sha256, write_json

STAGES = ["intake", "planning", "research", "calculation", "writing", "document", "review", "delivery"]
STATUSES = ["planned", "in_progress", "needs_review", "blocked", "done"]

def resume(project):
    path = project.path("state/workflow.json")
    if not path.exists():
        return None
    state = read_config(path)
    changed = {}
    for stage in STAGES:
        for item in state["stages"].get(stage, {}).get("evidence", []):
            saved = project.path(item["path"])
            if not saved.is_file() or sha256(saved) != item["sha256"]:
                changed.setdefault(stage, []).append(item["path"])
    return {**state, "changed_evidence": changed, "resume_at": next(iter(changed), state["current_stage"])}

def set_stage(project, name, status, note, evidence):
    if name not in STAGES or status not in STATUSES or not note.strip():
        raise ThesisError("Provide a known stage/status and a concrete note")
    if status == "done" and not evidence:
        raise ThesisError("A done stage needs actual evidence files; it does not imply thesis acceptance")
    files = []
    for filename in evidence:
        path = project.path(filename)
        if not path.is_file():
            raise ThesisError("Stage evidence file missing: " + filename)
        files.append({"path": project.relative(path), "sha256": sha256(path)})
    with project.lock():
        path = project.path("state/workflow.json")
        state = read_config(path) if path.exists() else {"stages": {}}
        state["stages"][name] = {"status": status, "updated_at": now(), "note": note, "evidence": files}
        state["current_stage"] = name
        state["limitation"] = "Stage completion is an operational checkpoint, not scientific or school approval"
        write_json(path, state)
        checkpoint = read_config(project.path("state/checkpoint.json"))
        checkpoint.update(stage=name, status=status, updated_at=now())
        write_json(project.path("state/checkpoint.json"), checkpoint)
        project.event("stage", stage=name, status=status, evidence=files)
    return state
