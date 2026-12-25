"""Evidence-to-argument scaffolding, targeted revisions, and external run protocols."""
from __future__ import annotations

from .storage import ThesisError, atomic_write, now, sha256, signature, write_json

PATHS = {
    "engineering-design": ["设计任务与边界", "工艺或系统方案比较", "模型与设计计算", "设备或模块选型", "验证、约束与局限"],
    "experimental": ["研究问题与假设", "材料、仪器与实验方案", "原始记录与数据处理", "结果与不确定性", "讨论与局限"],
    "simulation": ["问题与模型假设", "方程、几何及边界条件", "求解器与收敛验证", "网格或步长无关性", "验证、结果与局限"],
    "software": ["需求与可验证指标", "架构与方法", "实现及配置", "测试与基线比较", "结果、复现与局限"],
}

def plan(project, *, dry_run=False):
    rows = project.records()
    sources = [r for r in rows.values() if r["kind"] == "source"]
    matrix = {"generated_at": now(), "thesis_type": project.config["thesis_type"],
              "task_requirements": [{"source_id": r["id"], "locator": None, "deliverable": None,
                                     "metric_unit_and_limit": None, "constraints": [], "verification": None}
                                    for r in sources if r["role"] == "task_book"],
              "decisions": [], "counterexamples": [], "unresolved_questions": [],
              "source_signatures": {r["id"]: signature(r) for r in sources},
              "comparison": [{"source_id": r["id"], "question": None, "method": None, "evidence": None,
                              "contribution": None, "limits": None, "locators": []} for r in sources],
              "argument": {"problem": None, "research_question": None, "objectives": [], "method": None,
                           "validation": [], "contribution_scope": None},
              "degree_expectation": {"bachelor": "完整工程工作与可信验证", "master": "明确研究缺口与方法比较", "doctor": "原创知识贡献与充分论证"}[project.config["degree"]],
              "chapter_roles": PATHS[project.config["thesis_type"]], "status": "needs_author_input"}
    if not dry_run:
        write_json(project.path("manuscript/writing-plan.json"), matrix, overwrite=False)
        atomic_write(project.path("manuscript/terminology.csv"), "中文,English,缩写,首次定义位置,依据\n", overwrite=False)
        atomic_write(project.path("manuscript/00-outline.md"),
                     "# " + project.config["title"] + "\n\n" + "\n\n".join("## " + s + "\n\n<!-- 待作者根据任务书与证据填写；不是正文 -->" for s in matrix["chapter_roles"]), overwrite=False)
    return matrix

def missing_asset(project, request):
    required = {"title", "asset_type", "purpose", "origin_kind", "required_content", "source_requirements", "acceptance"}
    if not required.issubset(request):
        raise ThesisError("Missing asset request fields: " + ", ".join(sorted(required - request.keys())))
    allowed = request["asset_type"] == "schematic"
    if request.get("ai_image_allowed") and not allowed:
        raise ThesisError("AI imagery cannot replace measured plots, engineering drawings, or quoted figures")
    record = project.put({"kind": "asset", **request, "status": "missing", "ai_image_allowed": allowed,
                          "output_path": None})
    write_json(project.path(f"figures/{record['id']}.request.json"), record)
    return record

def run_protocol(project, request):
    required = {"title", "purpose", "inputs", "software", "method", "parameters", "expected_outputs", "validation", "environment"}
    if not required.issubset(request):
        raise ThesisError("Run protocol requires: " + ", ".join(sorted(required - request.keys())))
    run = project.put({"kind": "run", "title": request["title"], "execution": "not_run", "method": "external-protocol",
                       "environment": request["environment"], "outputs": {}, "protocol": request,
                       "depends_on": request.get("depends_on", [])})
    write_json(project.path(f"analysis/runs/{run['id']}.protocol.json"), run)
    return run

def revise(project, revision_id, *, path, old, new, response):
    rows = project.records()
    revision = rows.get(revision_id)
    if not revision or revision["kind"] != "revision":
        raise ThesisError("Expected revision ID")
    destination = project.path(path)
    if destination.suffix != ".md" or not destination.is_relative_to(project.configured("manuscript", "manuscript/chapters")):
        raise ThesisError("Targeted revision must address a manuscript Markdown file")
    text = destination.read_text(encoding="utf-8")
    if not old or text.count(old) != 1:
        raise ThesisError("Revision anchor is missing or ambiguous; resolve it explicitly")
    before = sha256(destination)
    backup = project.path(f"reviews/{revision_id}-{before[:12]}.before.md")
    atomic_write(backup, text, overwrite=False)
    atomic_write(destination, text.replace(old, new, 1))
    revision.update(status="addressed", response=response, freshness="current",
                    edit={"path": project.relative(destination), "before_sha256": before,
                          "after_sha256": sha256(destination), "backup": project.relative(backup)})
    return project.put(revision)

def comparison_change(new, baseline, *, higher_is_better=True):
    from decimal import Decimal
    new, baseline = Decimal(str(new)), Decimal(str(baseline))
    if not baseline:
        raise ThesisError("Relative change is undefined for a zero baseline")
    change = (new - baseline) / abs(baseline) * 100
    improvement = change if higher_is_better else -change
    return {"relative_change_percent": str(change), "improvement_percent": str(improvement),
            "higher_is_better": higher_is_better, "baseline": str(baseline), "new": str(new)}
