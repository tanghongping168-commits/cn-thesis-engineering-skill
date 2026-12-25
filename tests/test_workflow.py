import io
import json

import pytest

from thesis_core.audit import audit
from thesis_core.citations import bibliography, citation_keys, verify_doi
from thesis_core.cli import main
from thesis_core.ingest import ingest, source_card
from thesis_core.storage import ThesisError, sha256
from thesis_core.writing import missing_asset, plan, revise, run_protocol

def test_E10_citations_ignore_intervals_equations_and_code():
    text = "中文区间[1, 3]，引用[@zhang2024; @li2025, p. 3]。\n\n`[@fake]`\n\n$[@math]$"
    assert citation_keys(text) == ["zhang2024", "li2025"]

def test_BibTeX_nested_braces_and_duplicate_keys(project):
    project.path("sources/bibliography.bib").write_text('@article{a,title={{A nested {title}}},author={Li, A},year={2020}}\n@book{a,title={Other}}', encoding="utf-8")
    entries, duplicates = bibliography(project)
    assert entries["a"]["title"] == "Other" and duplicates == ["a"]

def test_E08_doi_mismatched_title_is_recorded_not_passed(project, monkeypatch):
    project.path("sources/bibliography.bib").write_text('@article{a,title={Invented title},year={2024},doi={10.1234/test}}', encoding="utf-8")
    payload = {"message": {"title": ["Actual title"], "published": {"date-parts": [[2023]]}, "author": []}}
    monkeypatch.setattr("thesis_core.citations.urlopen", lambda *a, **k: io.BytesIO(json.dumps(payload).encode()))
    result = verify_doi(project, "a")
    assert result["status"] == "mismatch" and {"title", "year"} <= set(result["differences"])
    assert result["content_support"] == "not_checked"

def test_E02_source_card_and_comparison_do_not_invent_reading(project):
    path = project.path("data/raw/reference.txt")
    path.write_text("Provided material", encoding="utf-8")
    row = ingest(project, path)["source"]
    card = source_card(project, row["id"])["card"]
    assert card["status"] == "needs_reading" and card["results"] == []
    matrix = plan(project)
    assert matrix["status"] == "needs_author_input" and len(matrix["comparison"]) == 1
    assert matrix["comparison"][0]["method"] is None

def test_E16_E18_external_run_protocol_distinguishes_planned_from_run(project):
    request = {"title": "软件基线测试", "purpose": "Measure latency", "inputs": [], "software": "local program",
               "method": "baseline comparison", "parameters": {}, "expected_outputs": ["raw timings"],
               "validation": ["check logs"], "environment": {"status": "unavailable"}}
    result = run_protocol(project, request)
    assert result["execution"] == "not_run" and result["outputs"] == {}

def test_E17_targeted_revision_changes_only_requested_passage(project):
    path = project.path("manuscript/chapters/01.md")
    path.write_text("# 标题\n\n原句。\n\n保留句。", encoding="utf-8")
    row = project.put({"kind": "revision", "title": "意见", "comment": "调整原句", "anchor": "原句。", "status": "open"})
    result = revise(project, row["id"], path=project.relative(path), old="原句。", new="修改句。", response="限定了结论范围")
    assert result["status"] == "addressed"
    assert path.read_text(encoding="utf-8") == "# 标题\n\n修改句。\n\n保留句。"
    assert project.path(result["edit"]["backup"]).exists()
    assert not project.path("manuscript/writing-plan.json").exists()

def test_E20_undiscovered_quantitative_claim_is_coverage_error(project):
    project.path("manuscript/chapters/01.md").write_text("# 结果\n\n准确率达到98%，提升12%。", encoding="utf-8")
    report = audit(project, "writing")
    assert "unregistered-quantitative-candidate" in {f["code"] for f in report["findings"]}

def test_missing_image_contract_never_allows_ai_measurement(project):
    request = {"title": "Measured graph", "asset_type": "data_plot", "origin_kind": "measurement", "purpose": "show raw data",
               "required_content": ["axis"], "source_requirements": ["CSV"], "acceptance": ["matches measurements"], "ai_image_allowed": True}
    with pytest.raises(ThesisError, match="AI"):
        missing_asset(project, request)
    request["ai_image_allowed"] = False
    assert missing_asset(project, request)["status"] == "missing"

def test_old_doc_preserved_without_false_conversion(project):
    path = project.path("data/raw/old.doc")
    path.write_bytes(b"binary-old-doc-fixture")
    result = ingest(project, path)
    assert result["blocks"] == 0 and result["warnings"]
    assert sha256(project.path(result["source"]["files"][0]["path"])) == sha256(path)

def test_cli_exit_codes_and_no_project_error(tmp_path, capsys):
    assert main(["--project", str(tmp_path), "status"]) == 2
    assert main(["--project", str(tmp_path), "init", "--title", "示例"]) == 0
    assert main(["--project", str(tmp_path), "audit", "--scope", "evidence"]) == 1
    assert main(["--project", str(tmp_path), "status"]) == 0

def test_offline_doi_returns_capability_missing(project):
    project.config["tools"]["network"] = "disabled"
    with pytest.raises(ThesisError) as error:
        verify_doi(project, "missing")
    assert error.value.code == 3
