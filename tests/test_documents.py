import pytest
from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml.ns import qn
from docx.shared import Pt

from conftest import assumption, formula
from thesis_core.audit import Findings, audit, school_gate
from thesis_core.documents import build, inspect_docx, record_page_review
from thesis_core.science import compute
from thesis_core.storage import ThesisError, read_config, write_json

def manuscript(project, text=None):
    project.path("manuscript/chapters/01.md").write_text(text or "# 绪论\n\n工程问题。\n\n## 方法\n\n$$a=b+c$$\n\n|变量|值|\n|---|---|\n|a|1|\n", encoding="utf-8")

def test_E11_E12_E13_native_document_and_toc_pending(project):
    manuscript(project, "# 绪论\n\n工程问题。\n\n## 方法\n\n$$\\frac{1}{2}=0.5$$\n\n"
                       "离子 $\\mathrm{SO}_{4}^{2-}$。\n\n"
                       "|变量|值|\n|---|---:|\n|a|1|\n\n: 表 1 试验数据\n")
    result = build(project)
    path = project.path(result["docx"])
    structure = inspect_docx(path)
    assert structure["headings"] >= 2
    assert structure["outline_levels"] >= 3
    assert structure["toc_fields"] == 1 and structure["toc_placeholder"]
    assert structure["math_nodes"] == 2 and structure["tables"] == 1
    assert not structure["raw_markers"]
    document = Document(path)
    assert document.element.xpath(".//m:oMathPara/m:oMath/m:f")
    ion = document.element.xpath(".//m:oMath/m:sSubSup")[0]
    assert "".join(node.text for node in ion.xpath("./m:sub//m:t", namespaces=ion.nsmap)) == "4"
    assert "".join(node.text for node in ion.xpath("./m:sup//m:t", namespaces=ion.nsmap)) == "2−"
    assert ion.xpath('./m:e//m:sty[@m:val="p"]', namespaces=ion.nsmap)
    table = document.tables[0]
    assert table._tbl.xpath("./w:tblPr/w:jc[@w:val='center']")
    assert table._tbl.xpath("./w:tblPr/w:tblBorders/w:top[@w:val='single']")
    assert table._tbl.xpath("./w:tblPr/w:tblBorders/w:bottom[@w:val='single']")
    assert table._tbl.xpath("./w:tblPr/w:tblBorders/w:insideV[@w:val='nil']")
    assert table.rows[0]._tr.xpath("./w:trPr/w:tblHeader")
    assert all(cell._tc.xpath("./w:tcPr/w:tcBorders/w:bottom[@w:sz='4']") for cell in table.rows[0].cells)
    assert table.cell(1, 1).paragraphs[0].alignment == WD_ALIGN_PARAGRAPH.RIGHT
    caption = next(p for p in document.paragraphs if p.text == "表 1 试验数据")
    assert caption._p.getnext() is table._tbl
    assert caption.paragraph_format.keep_with_next
    assert caption.style.paragraph_format.alignment == WD_ALIGN_PARAGRAPH.CENTER
    report = audit(project, "document")
    assert {"word-fields-not-updated", "page-review-pending", "school-profile-unconfirmed"} <= {f["code"] for f in report["findings"]}

def test_E21_manual_word_edits_cannot_be_overwritten(project):
    manuscript(project)
    result = build(project)
    destination = project.path(result["docx"])
    document = Document(destination)
    document.add_paragraph("导师直接修改")
    document.save(destination)
    with pytest.raises(ThesisError, match="edited"):
        build(project)
    assert "导师直接修改" in inspect_docx(destination)["text"]

def test_result_binding_and_stale_prevention(project):
    parent = assumption(project)
    compute(project, formula(project, parent)["id"])
    manuscript(project, "# 结果\n\n设计产能 {{RES-0001}}。\n")
    built = build(project)
    assert "100000.00" in inspect_docx(project.path(built["docx"]))["text"]
    parent["value"] = "110000"
    project.put(parent)
    with pytest.raises(ThesisError, match="Stale"):
        build(project)

def test_E15_conflicting_school_rules_block_build(project):
    manuscript(project)
    profile = read_config(project.path("requirements/school-profile.yaml"))
    profile["conflicts"] = [{"field": "font", "sources": ["学院要求", "学校要求"]}]
    write_json(project.path("requirements/school-profile.yaml"), profile)
    with pytest.raises(ThesisError, match="conflicts"):
        build(project)
    findings = Findings()
    school_gate(project, findings)
    assert any(f["code"] == "school-requirement-conflict" for f in findings.items)

def test_school_skeleton_retained_with_single_body_marker(project):
    document = Document()
    document.styles["Normal"].font.size = Pt(17)
    document.add_paragraph("学校封面：必须保留")
    document.add_paragraph("{{THESIS_BODY}}")
    document.add_paragraph("学校附录：必须保留")
    document.sections[0].header.paragraphs[0].text = "校方页眉"
    path = project.path("requirements/school-template/skeleton.docx")
    document.save(path)
    profile = read_config(project.path("requirements/school-profile.yaml"))
    profile["template"] = project.relative(path)
    write_json(project.path("requirements/school-profile.yaml"), profile)
    manuscript(project)
    output = build(project)
    text = inspect_docx(project.path(output["docx"]))["text"]
    assert text.index("学校封面") < text.index("绪论") < text.index("学校附录")
    assert "{{THESIS_BODY}}" not in text
    built = Document(project.path(output["docx"]))
    assert built.sections[0].header.paragraphs[0].text == "校方页眉"
    assert built.styles["Normal"].font.size.pt == 17
    assert not built.tables[0]._tbl.xpath("./w:tblPr/w:tblBorders")


def test_school_reference_styles_kept_and_explicit_fixed_spacing_applied(project):
    reference = Document()
    reference.styles["Normal"].font.name = "Arial"
    reference.styles["Normal"].font.size = Pt(16)
    reference.styles["Normal"].paragraph_format.line_spacing = Pt(18)
    reference.styles["Normal"].paragraph_format.line_spacing_rule = WD_LINE_SPACING.AT_LEAST
    reference.styles["Heading 1"].font.size = Pt(19)
    reference.styles.add_style("Table", WD_STYLE_TYPE.TABLE).font.size = Pt(10)
    theme = reference.part.part_related_by(RT.THEME)
    theme._blob = theme.blob.replace(b"Cambria", b"Georgia")
    reference.add_paragraph("样式样本不进入正文")
    path = project.path("requirements/school-template/reference.docx")
    reference.save(path)
    source_bytes = path.read_bytes()
    profile_path = project.path("requirements/school-profile.yaml")
    profile = read_config(profile_path)
    profile["reference_doc"] = project.relative(path)
    write_json(profile_path, profile)
    manuscript(project)
    result = build(project)
    output = project.path(result["docx"])
    built = Document(output)
    assert built.styles["Normal"].font.name == "Arial"
    assert built.styles["Normal"].font.size.pt == 16
    assert built.styles["Normal"].paragraph_format.line_spacing.pt == 18
    assert built.styles["Normal"].paragraph_format.line_spacing_rule == WD_LINE_SPACING.AT_LEAST
    assert built.styles["Heading 1"].font.size.pt == 19
    assert built.tables[0].style.font.size.pt == 10
    assert built.part.part_related_by(RT.THEME).blob == theme.blob
    assert not built.tables[0]._tbl.xpath("./w:tblPr/w:tblBorders")
    assert "样式样本不进入正文" not in inspect_docx(output)["text"]

    profile["format"] = {"line_spacing_pt": 22}
    write_json(profile_path, profile)
    build(project)
    style = Document(output).styles["Normal"].paragraph_format
    assert style.line_spacing.pt == 22
    assert style.line_spacing_rule == WD_LINE_SPACING.EXACTLY
    assert path.read_bytes() == source_bytes

    profile["format"]["line_spacing"] = 1.5
    write_json(profile_path, profile)
    with pytest.raises(ThesisError, match="line_spacing_pt"):
        build(project)

def test_crossrefs_caption_fields_and_equation_binding(project):
    # Explicitly exercise the 0.1.1 continuous-number / separate-caption layout.
    profile = project.path("requirements/school-profile.yaml")
    write_json(profile, {**read_config(profile), "format": {}})
    model = formula(project, assumption(project))
    project.put({"kind": "asset", "title": "系统方案", "origin_kind": "synthetic_example", "asset_type": "schematic",
                 "status": "planned", "purpose": "Test document fields", "ai_image_allowed": True})
    formula_id = model["id"]
    manuscript(project, "# 方法\n\n见图 {{REF:FIG-0001}}，见式 {{REF:" + formula_id + "}}。\n\n"
                       "{{CAPTION:FIG-0001}}\n\n{{EQ:" + formula_id + "}}\n\n{{CAPTION:" + formula_id + "}}\n")
    built = build(project)
    structure = inspect_docx(project.path(built["docx"]))
    assert structure["ref_fields"] == 2 and structure["seq_fields"] == 2
    assert structure["math_nodes"] == 1 and not structure["raw_markers"]
    from zipfile import ZipFile
    from lxml import etree
    with ZipFile(project.path(built["docx"])) as archive:
        root = etree.fromstring(archive.read("word/document.xml"))
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    start = root.xpath('//w:bookmarkStart[@w:name="thesis_FIG_0001"]', namespaces=ns)[0]
    bookmark_id = start.get("{" + ns["w"] + "}id")
    end = root.xpath('//w:bookmarkEnd[@w:id="' + bookmark_id + '"]', namespaces=ns)[0]
    assert start.getparent() is end.getparent()
    formula_bookmark = root.xpath('//w:bookmarkStart[@w:name="thesis_FML_0001"]', namespaces=ns)[0]
    equation = formula_bookmark.getparent().getprevious()
    assert equation.find("./" + qn("w:pPr") + "/" + qn("w:keepNext")) is not None
    assert equation.find(".//" + qn("m:oMath")) is not None

    manuscript(project, "# 方法\n\n见图 {{REF:FIG-0001}}。\n")
    with pytest.raises(ThesisError, match="matching caption bindings: FIG-0001"):
        build(project)
    manuscript(project, "# 方法\n\n{{CAPTION:FIG-0001}}\n\n{{CAPTION:FIG-0001}}\n")
    with pytest.raises(ThesisError, match="Duplicate Word caption binding: FIG-0001"):
        build(project)


def test_lost_word_math_cannot_replace_successful_output_or_manifest(project):
    manuscript(project)
    built = build(project)
    output, manifest = project.path(built["docx"]), project.path("state/build-manifest.json")
    previous = output.read_bytes(), manifest.read_bytes()
    for expression, message in [(r"\ce{H2O}", "editable Word equation"),
                                (r"\frac{1}{2}\tag{2-1}", "Word math cannot retain TeX tags or labels"),
                                (r"\frac{1}{2}\label{eq:x}", "Word math cannot retain TeX tags or labels")]:
        manuscript(project, "# 方法\n\n$$" + expression + "$$\n")
        with pytest.raises(ThesisError, match=message):
            build(project)
        assert (output.read_bytes(), manifest.read_bytes()) == previous

def test_missing_or_remote_images_do_not_get_silently_fetched(project):
    for image in ["https://example.com/figure.png", "figures/exported/missing.png", "../outside.png"]:
        manuscript(project, "# 图\n\n![图](" + image + ")\n")
        with pytest.raises(ThesisError):
            build(project)

def test_blind_review_flags_author_content(project):
    config = read_config(project.config_path)
    config["frontmatter"] = {"author": "张测试"}
    write_json(project.config_path, config)
    project.config = config
    manuscript(project, "# 方法\n\n正文仍留有张测试。\n")
    build(project, blind=True)
    report = audit(project, "document")
    assert "blind-review-identity-remains" in {f["code"] for f in report["findings"]}

def test_latex_output_has_native_math_source(project):
    manuscript(project)
    manifest = build(project, "latex")
    text = project.path(manifest["docx"]).read_text(encoding="utf-8")
    assert "ctexbook" in text and "a=b+c" in text
    assert not manifest["fields_updated"]

def test_page_review_cannot_skip_pages_or_use_stale_pdf(project):
    project.path("output/test.pdf").write_bytes(b"test fixture only")
    from thesis_core.storage import sha256
    digest = sha256(project.path("output/test.pdf"))
    write_json(project.path("state/build-manifest.json"), {"pdf": "output/test.pdf"})
    write_json(project.path("reviews/page-review.json"), {"pdf_sha256": digest, "pages": [{"page": 1}, {"page": 2}]})
    with pytest.raises(ThesisError, match="every"):
        record_page_review(project, {"pdf_sha256": digest, "reviewer": "reader", "pages": [{"page": 1, "verdict": "pass", "note": "fixture"}]})

def test_dry_build_has_no_outputs(project):
    manuscript(project)
    assert build(project, dry_run=True)["dry_run"]
    assert not project.path("output/thesis.docx").exists()
