import pytest

from conftest import assumption, formula, claim
from thesis_core.assets import plot_csv
from thesis_core.audit import Findings, audit
from thesis_core.documents import audit_latest, inspect_docx
from thesis_core.science import compute, check_engineering_case
from thesis_core.storage import Project, init_project, sha256, write_json
from thesis_core.writing import plan

def test_E11_bold_paragraphs_are_not_headings(project):
    from docx import Document
    document = Document()
    document.add_paragraph().add_run("只有加粗标题").bold = True
    destination = project.path("output/bold.docx")
    document.save(destination)
    write_json(project.path("state/build-manifest.json"), {"docx": "output/bold.docx", "inputs": {},
               "outputs": {"output/bold.docx": sha256(destination)}, "render": {}, "page_review": {}})
    findings = Findings()
    audit_latest(project, findings)
    assert "word-outline-missing" in {f["code"] for f in findings.items}

def test_E13_raw_markup_is_discovered(project):
    from docx import Document
    document = Document()
    document.add_paragraph(r"**残留标记** {{RES-9999}} \frac{a}{b}")
    path = project.path("output/raw.docx")
    document.save(path)
    assert len(inspect_docx(path)["raw_markers"]) == 3

def test_writing_review_invalidated_by_actual_manuscript_change(project):
    row = claim(project, compute(project, formula(project, assumption(project))["id"]))
    path = project.path("manuscript/chapters/chapter.md")
    path.write_text("Initial fixture text", encoding="utf-8")
    review = project.review(row["id"], "writing", "pass", "fixture reviewer", "actual fixture reading", "Read initial fixture",
                            [{"locator": "chapter.md:1", "observation": "Initial fixture text"}])
    path.write_text("Changed conclusion", encoding="utf-8")
    assert review["id"] in project.freshness()

def test_E04_asset_invalidates_after_parameter_change(project):
    parent = assumption(project)
    result = compute(project, formula(project, parent)["id"])
    data = project.path("data/processed/sensitivity.csv")
    data.write_text("x,y\n1,100000\n2,110000\n", encoding="utf-8")
    asset = plot_csv(project, project.relative(data), x="x", y="y", title="Synthetic sensitivity", origin="synthetic_example",
                     x_unit="dimensionless", y_unit="tonne/year", dependencies=[result["id"]])
    assert project.path(asset["output_path"]).is_file() and asset["status"] == "generated"
    parent["value"] = "110000"
    project.put(parent)
    assert asset["id"] in project.freshness()

@pytest.mark.parametrize("degree", ["bachelor", "master", "doctor"])
@pytest.mark.parametrize("thesis_type", ["engineering-design", "experimental", "simulation", "software"])
def test_degree_and_path_configs_have_distinct_expectations(tmp_path, degree, thesis_type):
    root = tmp_path / (degree + "-" + thesis_type)
    init_project(root, "Compatibility fixture", degree, thesis_type)
    planning = plan(Project(root), dry_run=True)
    assert planning["degree_expectation"] and len(planning["chapter_roles"]) == 5
    assert planning["thesis_type"] == thesis_type

def test_zero_stream_does_not_crash_engineering_case():
    result = check_engineering_case({"reactors": [{"id": "R", "working_volume_m3": 1, "operating_units": 1,
                                                  "complete_stream_m3_h": 0, "required_residence_h": 1}]})
    assert result["status"] == "fail" and result["findings"][0]["code"] == "invalid-physical-input"

def test_stale_run_blocks_calculation_scope_too(project):
    model = formula(project, assumption(project))
    compute(project, model["id"])
    project.review(model["id"], "model", "pass", "fixture reviewer", "definition check", "Identity model fixture",
                   [{"locator": "expression", "observation": "Output equals input by definition"}])
    project.path("analysis/runs/RUN-0001.execution.json").write_text("tampered", encoding="utf-8")
    assert "stale-evidence" in {f["code"] for f in audit(project, "calculation")["findings"]}

def test_word_localized_style_ids_preserve_heading_semantics(project):
    from docx import Document
    from docx.oxml.ns import qn
    document = Document()
    paragraph = document.add_heading("中文Word样式", 1)
    document.styles["Heading 1"].element.set(qn("w:styleId"), "1")
    document.styles["Heading 1"].name = "标题 1"
    paragraph._p.get_or_add_pPr().get_or_add_pStyle().val = "1"
    destination = project.path("output/localized.docx")
    document.save(destination)
    assert inspect_docx(destination)["headings"] == 1

def test_direct_outline_overrides_inherited_level(project):
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    document = Document()
    for paragraph, level in [(document.add_heading("Override to body", 1), "9"), (document.add_paragraph("Direct outline"), "0")]:
        node = OxmlElement("w:outlineLvl")
        node.set(qn("w:val"), level)
        paragraph._p.get_or_add_pPr().append(node)
    destination = project.path("output/direct-outline.docx")
    document.save(destination)
    assert inspect_docx(destination)["headings"] == 1
