"""Run the same observable probes with a selected unpacked Skill on PYTHONPATH."""
import argparse
import json
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET

from thesis_core import __version__
from thesis_core.audit import audit, manuscript_text
from thesis_core.documents import build, NS
from thesis_core.ingest import ingest
from thesis_core.results import import_results
from thesis_core.science import compute, propagate_uncertainty
from thesis_core.storage import init_project, Project, ThesisError, write_json, read_config
from thesis_core.writing import plan


def probe(root):
    init_project(root, "质量流量计算复核")
    project = Project(root)
    plan(project)
    evidence = project.path("data/raw/source.csv")
    evidence.write_text("title,value,unit\nFixture,1,kg\n", encoding="utf-8")
    src = ingest(project, evidence, role="data", origin="measurement", access="raw_data")["source"]
    run = project.put({"kind": "run", "title": "Import test fixture", "method": "file mismatch probe",
                       "execution": "pass", "environment": {"type": "fixture"}, "outputs": {}, "files": [project.relative(evidence)]})
    other = project.path("data/raw/other.csv")
    other.write_text("title,value,unit\nUnrelated,9,kg\n", encoding="utf-8")
    try:
        import_results(project, project.relative(other), src["id"], run["id"], "measurement")
        rejected = False
    except ThesisError:
        rejected = True
    mass = project.put({"kind": "assumption", "title": "演示质量", "origin_kind": "synthetic_example",
                        "value": "1", "unit": "kg", "basis": "software test fixture"})
    model = project.put({"kind": "formula", "title": "质量换算", "expression": "m", "latex": "M=m",
                         "output_unit": "g", "variables": {"m": {"record_id": mass["id"]}},
                         "assumptions": [mass["id"]]})
    result = compute(project, model["id"])
    chapter = project.path("manuscript/chapters/01.md")
    chapter.write_text("# 质量换算\n\n{{EQ:FML-0001}}\n\n{{CAPTION:FML-0001}}\n\n式 {{REF:FML-0001}}。\n", encoding="utf-8")
    school = project.path("requirements/school-profile.yaml")
    write_json(school, {**read_config(school), "format": {"numbering": "chapter", "equation_layout": "right"}})
    output = build(project)
    with ZipFile(project.path(output["docx"])) as package:
        doc = ET.fromstring(package.read("word/document.xml"))
    row = any(tr.find(".//m:oMath", NS) is not None and tr.find(".//w:bookmarkStart[@w:name='thesis_FML_0001']", NS) is not None
              for tr in doc.findall(".//w:tr", NS))
    project.path("manuscript/chapters/02.md").write_text("# 新增验证\n\n待复核。", encoding="utf-8")
    document_flags = [item["code"] for item in audit(project, "document")["findings"]]
    result["unit"] = "kg"
    project.put(result)
    calc_flags = [item["code"] for item in audit(project, "calculation")["findings"]]
    tiny = propagate_uncertainty({"expression": "1/x", "inputs": {
        "x": {"value": "1e-9", "unit": "s", "standard_uncertainty": "1e-12"}},
        "output_unit": "Hz", "basis": "derivative regression fixture"})
    return {"version": __version__, "checks": {
        "outline_excluded": not any(p.name == "00-outline.md" for p in manuscript_text(project)[0]),
        "unrelated_raw_file_rejected": rejected, "inline_right_equation_number": row,
        "new_chapter_invalidates_build": "document-snapshot-stale" in document_flags,
        "changed_result_unit_detected": "result-unit-mismatch" in calc_flags,
        "tiny_input_uncertainty_correct": abs(tiny["standard_uncertainty"] / 1e6 - 1) < 1e-6},
        "uncertainty_hz": tiny["standard_uncertainty"], "analytical_uncertainty_hz": 1e6,
        "scope": "isolated software fixtures, not measurements or a quality score"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("workspace", type=Path)
    args = parser.parse_args()
    result = probe(args.workspace.resolve())
    write_json(args.workspace / "comparison.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
