"""Behavioral regressions from 0.2.0. Fixtures are not evidence of a physical experiment."""
import json
import re
from zipfile import ZipFile

from docx import Document
from lxml import etree
import pytest

from conftest import assumption, formula, claim
from thesis_core.assets import plot_csv, result_table
from thesis_core.audit import audit, manuscript_text
from thesis_core.citations import check_excerpt
from thesis_core.documents import build, inspect_docx, NS
from thesis_core.ingest import ingest, fetch_pdf
from thesis_core.literature_search import search
from thesis_core.results import import_results
from thesis_core.school import inspect_template
from thesis_core.science import compute, sensitivity, recalculate, propagate_uncertainty, evaluate
from thesis_core.storage import sha256, read_config, write_json, ThesisError
from thesis_core.workflow import set_stage, resume
from thesis_core.writing import plan


def codes(project, scope):
    return {f["code"] for f in audit(project, scope)["findings"]}


def test_outline_and_chapter_addition(project):
    plan(project)
    assert not manuscript_text(project)[0]
    chapter = project.path("manuscript/chapters/01.md")
    chapter.write_text("# 研究对象\n\n原稿。", encoding="utf-8")
    build(project)
    target = assumption(project)
    review = project.review(target["id"], "writing", "pass", "fixture", "read", "initial",
                            [{"locator": "01.md", "observation": "fixture paragraph"}])
    project.path("manuscript/chapters/02.md").write_text("# 第二章", encoding="utf-8")
    assert review["id"] in project.freshness()
    assert "document-snapshot-stale" in codes(project, "document")
    assert "writing-review-pending" in codes(project, "writing")


def test_superseding_review_and_stage_resume(project):
    target = assumption(project)
    for verdict in ("pass", "fail"):
        project.review(target["id"], "writing", verdict, "fixture", "read", verdict,
                       [{"locator": "01.md", "observation": "fixture paragraph"}])
    name = "manuscript/chapters/01.md"
    project.path(name).write_text("# 方法", encoding="utf-8")
    project.review(target["id"], "writing", "pass", "fixture", "read", "checked",
                   [{"locator": "01.md", "observation": "fixture paragraph"}])
    project.review(target["id"], "writing", "fail", "fixture", "read", "missing results",
                   [{"locator": "01.md", "observation": "fixture paragraph"}])
    assert "writing-review-pending" in codes(project, "writing")
    set_stage(project, "writing", "done", "fixture", [name])
    set_stage(project, "document", "planned", "render", [])
    project.path(name).write_text("# 修订", encoding="utf-8")
    assert resume(project)["resume_at"] == "writing"


def test_paragraph_binding_and_source_access(project):
    sample = project.path("data/raw/paper.txt")
    sample.write_text("原文行一\n这里的计算只适用于常温。", encoding="utf-8")
    source = ingest(project, sample, access="abstract", citekey="abc")["source"]
    result = compute(project, formula(project, assumption(project))["id"])
    row = claim(project, result)
    row["evidence_ids"] = [source["id"]]
    project.put(row)
    chapter = project.path("manuscript/chapters/01.md")
    chapter.write_text("# 方法\n\n<!-- claim:CLM-0001 -->\n本段未引。\n\n另段 [@abc] {{RES-0001}}。", encoding="utf-8")
    assert {"claim-result-not-in-paragraph", "claim-citation-not-in-paragraph"} <= codes(project, "writing")
    assert "core-paper-needs-original" in codes(project, "evidence")
    with pytest.raises(ThesisError):
        check_excerpt(project, source["id"], "line:2", "常温")
    source["access_level"] = "full_text"
    project.put(source)
    assert check_excerpt(project, source["id"], "line:2", "常 温", row["id"])["status"] == "located"
    assert check_excerpt(project, source["id"], "line:1", "常温")["status"] == "mismatch"
    chapter.write_text("# 方法\n\n<!-- claim:CLM-0001 -->\n\n本段 [@abc] {{RES-0001}}。", encoding="utf-8")
    assert not {"claim-result-not-in-paragraph", "claim-citation-not-in-paragraph"} & codes(project, "writing")


def test_original_file_and_bad_import_no_partial_writes(project):
    path = project.path("data/raw/original.csv")
    path.write_text("title,value,unit\nfixture,1,kg\nbad,?,kg\n", encoding="utf-8")
    src = ingest(project, path, role="data", origin="measurement", access="raw_data")["source"]
    run = project.put({"kind": "run", "title": "fixture", "method": "fixture", "execution": "pass",
                       "environment": {}, "outputs": {}, "files": [project.relative(path)]})
    other = project.path("data/raw/other.csv")
    other.write_text("title,value,unit\nfixture,12,kg\n", encoding="utf-8")
    for filename, message in [(other, "does not match"), (path, "Row 2")]:
        with pytest.raises(ThesisError, match=message):
            import_results(project, project.relative(filename), src["id"], run["id"], "measurement")
    assert not project.records("result")


def test_sensitivity_and_recalculation_dag(project):
    v = assumption(project, "2", "mm")
    v["range"] = {"min_exclusive": "0"}
    project.put(v)
    first = formula(project, v, "capacity**2", "mm**2")
    a = compute(project, first["id"])
    second = formula(project, a, "capacity*3", "mm**2")
    b = compute(project, second["id"], decimal_places=4)
    clm = claim(project, b)
    test = sensitivity(project, first["id"], "capacity", ["1", "2", "4"], "data/processed/s.csv")
    assert [float(s["relative_change_pct"]) for s in test["scenarios"]] == [-75, 0, 300]
    with pytest.raises(ThesisError, match="violates"):
        sensitivity(project, first["id"], "capacity", ["0"])
    project.put({**v, "value": "4"})
    project.refresh()
    dry = recalculate(project, dry_run=True)
    assert dry["order"] == [first["id"], a["id"], second["id"], b["id"]]
    assert project.records()[b["id"]]["display"]["value"] == "12.0000"
    report = recalculate(project)
    assert not report["skipped"] and clm["id"] in report["remaining_stale"]
    assert project.records()[b["id"]]["display"]["value"] == "48.0000"
    changed = project.records()[a["id"]]
    project.put({**changed, "unit": "m"})
    assert {"result-unit-mismatch", "run-output-mismatch"} <= codes(project, "calculation")


def test_tiny_values_and_non_differentiable_points():
    from fractions import Fraction
    assert evaluate("1.000000000000000001-1", {}) == Fraction(1, 10**18)
    request = {"expression": "1/x", "inputs": {"x": {"value": "1e-9", "unit": "s", "standard_uncertainty": "1e-12"}},
               "output_unit": "Hz", "basis": "analytical derivative"}
    assert propagate_uncertainty(request)["standard_uncertainty"] == pytest.approx(1e6)
    with pytest.raises(ThesisError, match="Covariance"):
        propagate_uncertainty({**request, "covariance": [[0]]})
    request["inputs"]["x"]["value"] = "0"
    with pytest.raises(ThesisError, match="derivative"):
        propagate_uncertainty({**request, "expression": "abs(x)", "output_unit": "s"})


@pytest.mark.parametrize("suffix,text", [
    (".txt", "%0 Journal Article\n%A 甲\n%T 梁的挠度\n%J 示例\n%D 2020"),
    (".enw", "RT Journal Article\nA1 甲\nT1 梁的挠度\nJF 示例\nYR 2020"),
    (".ris", "TY  - JOUR\nTI  - 梁的挠度\nAU  - 甲\nPY  - 2020\nER  - \n"),
    (".bib", "@article{t, title={梁的挠度},author={甲},year={2020}}"),
    (".json", '[{"id":"t","title":"梁的挠度","type":"article-journal","issued":{"date-parts":[[2020]]}}]'),
    (".xml", "<xml><records><record><ref-type name='Journal Article'>17</ref-type><titles><title>梁的挠度</title></titles><dates><year>2020</year></dates></record></records></xml>"),
])
def test_chinese_library_formats_offline(project, suffix, text):
    project.config["tools"]["network"] = "disabled"
    path = project.path("sources/import" + suffix)
    path.write_text(text, encoding="gb18030" if suffix == ".txt" else "utf-8")
    r = search(["beam"], "local", 2, project=project, libraries=[path], concepts=["梁|beam", "挠度|deflection"])
    assert r["status"] == "completed", r["requests"]
    entry = r["candidates"][0]["records"][0]
    assert len(entry["matched_concepts"]) == 2 and entry["year"] == 2020
    assert not project.records("source")
    assert not search(["无关项"], "local", 2, libraries=[path])["candidates"]
    with pytest.raises(ThesisError, match="disabled"):
        fetch_pdf(project, "https://example.org/data.pdf")


def test_provider_direction_and_retraction(monkeypatch):
    import io
    from urllib.parse import parse_qs, urlsplit
    queries = []
    def fetch(req, timeout):
        queries.append(parse_qs(urlsplit(req.full_url).query))
        return io.BytesIO(json.dumps({"meta": {"count": 2}, "results": [
            {"id": "W1", "display_name": "beam", "authorships": [], "is_retracted": True},
            {"id": "W2", "display_name": "other", "authorships": []}]}).encode())
    monkeypatch.setattr("thesis_core.literature_search.urlopen", fetch)
    report = search(["beam"], "openalex-zh,semantic,references,citations", 2, seed="W123")
    assert queries[0]["filter"] == ["language:zh"] and queries[1]["search.semantic"] == ["beam"]
    assert queries[2]["filter"] == ["cited_by:W123"] and queries[3]["filter"] == ["cites:W123"]
    assert report["candidates"][-1]["retraction_flag"] and len(report["candidates"]) == 2


def test_grouped_plot_and_table(project):
    result = compute(project, formula(project, assumption(project))["id"])
    info = result_table(project, [result["id"]], "output/a.docx", "表格样例")
    assert info["asset"]["id"] == "TAB-0001"
    path = project.path("data/raw/d.csv")
    path.write_text("x,y,method\n1,2,baseline\n2,4,baseline\n1,3,variant\n2,5,variant", encoding="utf-8")
    plot = plot_csv(project, project.relative(path), x="x", y="y", title="fixture", origin="synthetic_example",
                    x_unit="mm", y_unit="mm", group="method", embedded=True)
    assert plot["data"]["series"] == ["baseline", "variant"]
    svg = project.path("figures/editable/FIG-0001.svg").read_text(encoding="utf-8")
    assert "stroke-dasharray" in svg and "baseline" in svg and "variant" in svg and "fixture" not in svg


@pytest.mark.parametrize("separator", ["-", "."])
def test_chapter_number_and_borderless_omml(project, separator):
    for _ in range(3):
        formula(project, assumption(project))
    path = project.path("requirements/school-profile.yaml")
    profile = read_config(path)
    profile["format"]["number_separator"] = separator
    write_json(path, profile)
    chapter = project.path("manuscript/chapters/01.md")
    chapter.write_text("# 甲\n\n见式（{{REF:FML-0003}}）。\n\n{{EQ:FML-0001}}\n\n{{EQ:FML-0002}}\n\n# 乙\n\n{{EQ:FML-0003}}", encoding="utf-8")
    manifest = build(project)
    output = project.path(manifest["docx"])
    assert list(manifest["details"]["caption_bindings"].values()) == ["1"+separator+"1","1"+separator+"2","2"+separator+"1"]
    with ZipFile(output) as archive:
        root = etree.fromstring(archive.read("word/document.xml"))
    assert len(root.xpath("//w:tr[.//m:oMath][.//w:bookmarkStart]", namespaces=NS)) == 3
    assert len(root.xpath('//w:tblLook[@w:firstRow="0"]', namespaces=NS)) == 3
    assert all(t.alignment == 1 for t in Document(output).tables)
    xml = inspect_docx(output)
    assert xml["math_nodes"] == 3 and xml["ref_fields"] == 1
    chapter.write_text("# 方法\n\n{{EQ:FML-0001}}\n\n{{CAPTION:FML-0002}}", encoding="utf-8")
    with pytest.raises(ThesisError, match="immediately"):
        build(project)


def test_template_observation_no_changes(project):
    from docx.shared import Mm
    path = project.path("requirements/school-template/sample.docx")
    doc = Document()
    doc.sections[0].left_margin = Mm(31)
    doc.sections[0].footer.paragraphs[0].text = "教学页脚"
    doc.add_paragraph("{{THESIS_BODY}}")
    doc.save(path)
    report = inspect_template(path)
    assert report["sha256"] == sha256(path) and report["body_markers"] == 1
    assert report["sections"][0]["mm"]["left"] == pytest.approx(31, abs=.03)
    assert any(re.search("教学页脚", s["sample"]) for s in report["headers_footers"])


def test_abstract_refresh_and_units(project):
    project.config["frontmatter"] = {"abstract_zh": "计算值 {{RES-0001}} mm。", "abstract_en": "Result {{RES-0001}} mm."}
    write_json(project.config_path, project.config)
    a = assumption(project, "3", "mm")
    compute(project, formula(project, a, unit="mm")["id"])
    project.path("manuscript/chapters/01.md").write_text("# 结果\n\n端挠度为 {{RES-0001}} mm。", encoding="utf-8")
    build(project)
    project.put({**a, "value": "4"})
    recalculate(project)
    doc = Document(project.path(build(project)["docx"]))
    combined = "".join(p.text for p in doc.paragraphs)
    assert combined.count("4.00\u00a0mm") == 3 and "3.00" not in combined
    assert "{{RES-0001}}" in project.config["frontmatter"]["abstract_zh"]


def test_negative_baseline(project):
    v = assumption(project, "-2", "mm")
    m = formula(project, v, unit="mm")
    assert sensitivity(project, m["id"], "capacity", ["-1"])["scenarios"][0]["relative_change_pct"] == "50"
