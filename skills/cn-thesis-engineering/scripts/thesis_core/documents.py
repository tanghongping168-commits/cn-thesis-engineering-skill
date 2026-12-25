"""Pandoc AST -> native Word/LaTeX, skeleton composition, real render and page review."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from zipfile import ZipFile
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

from .ingest import safe_zip_read
from .storage import ThesisError, atomic_write, now, read_config, sha256, validate, write_json
from .contracts import SCHOOL_SCHEMA

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
NS = {"w": W[1:-1], "m": "http://schemas.openxmlformats.org/officeDocument/2006/math"}
STYLES = {"gbt7714-2025-" + mode: Path(__file__).with_name(f"china-national-standard-gb-t-7714-2025-{mode}.csl")
          for mode in ("numeric", "author-date")}

def pandoc_path():
    binary = shutil.which("pandoc")
    if not binary:
        try:
            import pypandoc
            binary = pypandoc.get_pandoc_path()
        except (ImportError, OSError) as error:
            raise ThesisError("Pandoc unavailable; install documents extra", 3) from error
    return str(binary)

def invoke_pandoc(arguments, text=None, cwd=None):
    try:
        completed = subprocess.run([pandoc_path(), *arguments], input=text, text=True, encoding="utf-8",
                                   cwd=cwd, capture_output=True, timeout=120, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ThesisError(f"Pandoc execution unavailable: {error}", 3) from error
    if completed.returncode:
        raise ThesisError(f"Pandoc failed: {completed.stderr.strip()}")
    return completed.stdout, completed.stderr

def field_xml(instruction, fallback="待更新", bookmark=None, bookmark_id=0, prefix=""):
    start = f'<w:bookmarkStart w:id="{bookmark_id}" w:name="{bookmark}"/>' if bookmark else ""
    end = f'<w:bookmarkEnd w:id="{bookmark_id}"/>' if bookmark else ""
    return (start + (f'<w:r><w:t>{escape(prefix)}</w:t></w:r>' if prefix else "")
            + '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> '
            + escape(instruction) + ' </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r>'
            + '<w:r><w:t>' + escape(fallback) + '</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>' + end)

def bookmark_name(key):
    return "thesis_" + key.replace("-", "_")

def manuscript_ast(project, output_format, settings=None, frontmatter=None):
    from .audit import manuscript_text
    paths, text = manuscript_text(project)
    if not paths:
        raise ThesisError("No Markdown chapters found")
    rows = project.records()
    stale = project.freshness(rows)
    bindings = []
    def bind_result(match):
        key = match[1]
        if key not in rows or rows[key]["kind"] != "result":
            raise ThesisError(f"Unresolved result: {key}")
        if key in stale:
            raise ThesisError(f"Stale result cannot enter a document: {key}", 1)
        bindings.append(key)
        return rows[key]["display"]["value"]
    result_pattern = re.compile(r"\{\{(RES-\d+)\}\}")
    text = result_pattern.sub(bind_result, text)
    for name in ("abstract_zh", "abstract_en"):
        if frontmatter and frontmatter.get(name):
            frontmatter[name] = result_pattern.sub(bind_result, frontmatter[name])
    raw, warnings = invoke_pandoc(["--from=markdown+tex_math_dollars+citations-implicit_figures", "--to=json"], text, project.root)
    ast = json.loads(raw)
    settings = settings or {}
    chapter = 0
    counts = {}
    by_chapter = settings.get("numbering") == "chapter"
    right = output_format == "docx" and settings.get("equation_layout") == "right"
    if right:
        # The old syntax used two adjacent paragraphs. Insert the second for a standalone EQ.
        blocks = []
        for block in ast["blocks"]:
            inline = block["c"] if block["t"] == "Para" else []
            token = inline[0]["c"] if len(inline) == 1 and inline[0]["t"] == "Str" else ""
            if re.fullmatch(r"\{\{CAPTION:FML-\d+\}\}", token):
                if not blocks or blocks[-1] != block:
                    raise ThesisError("Formula caption must immediately follow its own standalone EQ")
                continue
            blocks.append(block)
            if re.fullmatch(r"\{\{EQ:FML-\d+\}\}", token):
                blocks.append({"t": "Para", "c": [{"t": "Str", "c": token.replace("EQ:", "CAPTION:")}]})
        ast["blocks"] = blocks
    captions = {}
    word_refs = set()
    next_bookmark = 10000
    def walk(node):
        nonlocal next_bookmark, chapter
        if isinstance(node, list):
            result = []
            for value in node:
                transformed = walk(value)
                if isinstance(value, dict) and value.get("t") == "Str" and isinstance(transformed, list):
                    result.extend(transformed)
                else:
                    result.append(transformed)
            return result
        if not isinstance(node, dict):
            return node
        if node.get("t") == "Header" and node["c"][0] == 1 and "unnumbered" not in node["c"][1][1]:
            chapter += 1
            if by_chapter:
                counts.clear()
        if node.get("t") == "Math" and output_format == "docx":
            if re.search(r"\\(?:tag\*?|label)\s*\{", node["c"][1]):
                raise ThesisError("Word math cannot retain TeX tags or labels. Use the FML caption and reference bindings.")
            return node
        if node.get("t") == "Image":
            target = node["c"][2][0]
            if re.match(r"^[a-z]+:", target, re.I):
                raise ThesisError("Embed retained local image files; remote image fetching is disabled")
            path = project.path(target)
            if not path.is_file():
                raise ThesisError(f"Missing image: {target}; create an asset request instead")
        if node.get("t") == "Str":
            value = node["c"]
            pattern = r"\{\{(?:REF|CAPTION|EQ):(?:FIG|TAB|FML)-\d+\}\}"
            spans = list(re.finditer(pattern, value))
            if spans and not (len(spans) == 1 and spans[0].span() == (0, len(value))):
                result, start = [], 0
                for span in spans:
                    if span.start() > start:
                        result.append({"t": "Str", "c": value[start:span.start()]})
                    result.append(walk({"t": "Str", "c": span.group()}))
                    start = span.end()
                if start < len(value):
                    result.append({"t": "Str", "c": value[start:]})
                return result
            match = re.fullmatch(r"\{\{(REF|CAPTION|EQ):((?:FIG|TAB|FML)-\d+)\}\}", value)
            if match:
                action, key = match.groups()
                record = rows.get(key)
                if not record or key in stale:
                    raise ThesisError(f"Missing or stale document binding: {key}", 1)
                if action == "EQ":
                    if record["kind"] != "formula":
                        raise ThesisError("Equation binding needs a formula")
                    return walk({"t": "Math", "c": [{"t": "DisplayMath"}, record["latex"]]})
                if output_format == "latex":
                    command = "\\ref{" + key + "}" if action == "REF" else "\\label{" + key + "}" + record["title"]
                    return {"t": "RawInline", "c": ["latex", command]}
                if action == "REF":
                    word_refs.add(key)
                    return {"t": "RawInline", "c": ["openxml", field_xml("REF " + bookmark_name(key) + " \\h")]}
                if key in captions:
                    raise ThesisError(f"Duplicate Word caption binding: {key}")
                sequence = {"TAB": "表", "FIG": "图", "FML": "式"}[key[:3]]
                if by_chapter and chapter == 0:
                    raise ThesisError("Chapter numbering requires a numbered first-level heading before a caption")
                number = counts[sequence] = counts.get(sequence, 0) + 1
                prefix = str(chapter) + settings.get("number_separator", "-") if by_chapter else ""
                captions[key] = prefix + str(number)
                next_bookmark += 1
                instruction = "SEQ " + sequence + " \\* ARABIC" + (" \\s 1" if by_chapter else "")
                field = field_xml(instruction, str(number), bookmark_name(key), next_bookmark, prefix)
                if right and sequence == "式":
                    content = '<w:r><w:t>（</w:t></w:r>' + field + '<w:r><w:t>）</w:t></w:r>'
                else:
                    content = '<w:r><w:t xml:space="preserve">' + sequence + ' </w:t></w:r>' + field
                    content += '<w:r><w:t xml:space="preserve"> ' + escape(record["title"]) + '</w:t></w:r>'
                return {"t": "RawInline", "c": ["openxml", content]}
        return {key: walk(value) for key, value in node.items()}
    ast = walk(ast)
    missing = sorted(word_refs - captions.keys())
    if missing:
        raise ThesisError("Word cross-references need matching caption bindings: " + ", ".join(missing))
    return ast, paths, {"chapters": [project.relative(p) for p in paths], "result_bindings": sorted(set(bindings)),
                        "caption_bindings": captions, "pandoc_warnings": warnings}

def configure_styles(document, profile):
    from docx.enum.text import WD_LINE_SPACING
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt, RGBColor
    settings = profile.get("format", {})
    generic = not (profile.get("reference_doc") or profile.get("template"))
    for name in ["Normal", "Body Text", "First Paragraph", "Heading 1", "Heading 2", "Heading 3", "Caption", "TOC Heading", "Title", "Subtitle", "TOC 1", "TOC 2", "TOC 3"]:
        if name not in document.styles:
            continue
        style = document.styles[name]
        latin = settings.get("latin_font", "Times New Roman" if generic else None)
        cjk = settings.get("cjk_font", "宋体" if generic else None)
        heading = name.startswith("Heading")
        size = settings.get("heading_size_pt" if heading else "body_size_pt", (14 if heading else 12) if generic else None)
        if latin is not None:
            style.font.name = latin
        if cjk is not None:
            fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
            fonts.set(qn("w:eastAsia"), cjk)
            fonts.attrib.pop(qn("w:eastAsiaTheme"), None)
        if size is not None:
            style.font.size = Pt(size)
        if "line_spacing_pt" in settings:
            style.paragraph_format.line_spacing = Pt(settings["line_spacing_pt"])
            style.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
        elif generic or "line_spacing" in settings:
            style.paragraph_format.line_spacing = settings.get("line_spacing", 1.5)
        if generic:
            style.font.color.rgb = RGBColor(0, 0, 0)
            style.font.italic = False
            if name == "Caption":
                style.font.size = Pt(10.5)
            if name == "Heading 1" and "heading_size_pt" not in settings:
                style.font.size = Pt(16)
            border = style.element.find(qn("w:pPr") + "/" + qn("w:pBdr"))
            if border is not None:
                border.getparent().remove(border)
        if heading and generic:
            ppr = style.element.get_or_add_pPr()
            outline = ppr.find(qn("w:outlineLvl"))
            if outline is None:
                outline = OxmlElement("w:outlineLvl")
                ppr.append(outline)
            outline.set(qn("w:val"), str(int(name[-1]) - 1))
            style.paragraph_format.keep_with_next = True
    for section in document.sections:
        if generic:
            section.page_width, section.page_height = Mm(210), Mm(297)
        for side in ["top", "bottom", "left", "right"]:
            if generic or side in settings.get("margins_mm", {}):
                setattr(section, side + "_margin", Mm(settings.get("margins_mm", {}).get(side, 25.4)))


def configure_body_layout(document, profile):
    from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor
    from docx.text.paragraph import Paragraph

    generic = not (profile.get("reference_doc") or profile.get("template"))
    settings = profile.get("format", {})
    first_heading = True
    if generic:
        for table in document.tables:
            if table.style.style_id == "Table":
                apply_three_line_table(table)
                for row in table.rows:
                    row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
                    for cell in row.cells:
                        for p in cell.paragraphs:
                            p.paragraph_format.line_spacing = 1.0
                            p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(3)
                            for run in p.runs:
                                run.font.size = Pt(10.5)
    caption_style = next((style for style in document.styles if style.style_id == "Caption"), None)
    for paragraph in document.paragraphs:
        field = next((n.text.strip() for n in paragraph._p.xpath(".//w:instrText")
                      if (n.text or "").lstrip().startswith("SEQ ")), "")
        if field.startswith("SEQ 式") and settings.get("equation_layout") == "right":
            prior = paragraph._p.getprevious()
            if prior is None or prior.tag != qn("w:p") or not prior.xpath(".//m:oMath"):
                raise ThesisError("Right equation number requires a standalone editable equation")
            section = document.sections[-1]
            width = section.page_width - section.left_margin - section.right_margin
            table = document.add_table(rows=1, cols=3)
            table.autofit = False
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            # Pandoc's Table style adds a bottom rule to first-row cells, even with nil table borders.
            look = table._tbl.tblPr.find(qn("w:tblLook"))
            look.set(qn("w:val"), "0600")
            for key in ("firstRow", "lastRow", "firstColumn", "lastColumn"):
                look.set(qn("w:" + key), "0")
            for key in ("noHBand", "noVBand"):
                look.set(qn("w:" + key), "1")
            table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
            prior.addprevious(table._tbl)
            borders = OxmlElement("w:tblBorders")
            for edge in ("top", "bottom", "left", "right", "insideH", "insideV"):
                rule = OxmlElement("w:" + edge)
                rule.set(qn("w:val"), "nil")
                borders.append(rule)
            table._tbl.tblPr.insert_element_before(borders, "w:tblLayout", "w:tblLook")
            for index, ratio in enumerate((0.16, 0.68, 0.16)):
                cell = table.cell(0, index)
                cell.width = table.columns[index].width = int(width * ratio)
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                if index:
                    p = Paragraph(prior, document._body) if index == 1 else paragraph
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if index == 1 else WD_ALIGN_PARAGRAPH.RIGHT
                    p.paragraph_format.first_line_indent = Pt(0)
                    p.paragraph_format.line_spacing = 1.0
                    p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(5)
                    cell._tc.replace(cell.paragraphs[0]._p, p._p)
        elif field:
            if caption_style is not None:
                paragraph.style = caption_style
            if generic:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            if field.startswith("SEQ 表"):
                paragraph.paragraph_format.keep_with_next = True
            prior_content = {"图": ".//w:drawing", "式": ".//m:oMath"}.get(field.split()[1])
            if prior_content:
                prior = paragraph._p.getprevious()
                if prior is not None and prior.tag == qn("w:p") and prior.xpath(prior_content):
                    Paragraph(prior, document._body).paragraph_format.keep_with_next = True
        elif paragraph.style.style_id == "TableCaption":
            paragraph.paragraph_format.keep_with_next = True
        elif paragraph.style.name == "Heading 1":
            if not first_heading and settings.get("chapter_new_page"):
                paragraph.paragraph_format.page_break_before = True
            first_heading = False
        elif paragraph._p.xpath(".//w:drawing"):
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph.paragraph_format.first_line_indent = Pt(0)
            paragraph.paragraph_format.line_spacing = 1.0
        elif paragraph.style.name in {"Normal", "First Paragraph", "Body Text"} and (generic or "first_line_chars" in settings):
            paragraph.paragraph_format.first_line_indent = Pt(settings.get("first_line_chars", 2) * settings.get("body_size_pt", 12))
    if not generic:
        return
    if "Table Caption" in document.styles:
        style = document.styles["Table Caption"]
        style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        style.font.name = profile.get("format", {}).get("latin_font", "Times New Roman")
        style.font.color.rgb = RGBColor(0, 0, 0)
        style.font.size = Pt(10.5)
        style.font.italic = False
        style.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), profile.get("format", {}).get("cjk_font", "宋体"))


def apply_three_line_table(table):
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls, qn

    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    props = table._tbl.tblPr
    table_borders = ('<w:tblBorders ' + nsdecls("w") + '><w:top w:val="single" w:sz="8" w:color="000000"/>'
                     '<w:left w:val="nil"/><w:bottom w:val="single" w:sz="8" w:color="000000"/>'
                     '<w:right w:val="nil"/><w:insideH w:val="nil"/><w:insideV w:val="nil"/></w:tblBorders>')
    header_rule = ('<w:tcBorders ' + nsdecls("w") + '><w:bottom w:val="single" w:sz="4" w:color="000000"/>'
                   '</w:tcBorders>')
    prior = props.find(qn("w:tblBorders"))
    if prior is not None:
        props.remove(prior)
    props.insert_element_before(parse_xml(table_borders), "w:shd", "w:tblLayout", "w:tblCellMar", "w:tblLook")
    header = None
    for row in table.rows:
        marker = row._tr.find(qn("w:trPr") + "/" + qn("w:tblHeader"))
        if marker is None or marker.get(qn("w:val"), "true") in ("0", "false", "off"):
            break
        header = row
    if header is not None:
        for cell in header._tr.tc_lst:
            tcpr = cell.get_or_add_tcPr()
            tcpr.insert_element_before(parse_xml(header_rule), "w:shd", "w:noWrap", "w:tcMar", "w:textDirection", "w:tcFitText", "w:vAlign")

def paired_composer(document):
    from docxcompose.composer import Composer
    from docx.oxml.ns import qn
    class PairedComposer(Composer):
        def renumber_bookmarks(self):
            # Starts and ends can be nested. Renumber by actual pairs, never by two separate list positions.
            active = {}
            counter = 0
            for element in self.doc.element.body.iter():
                if element.tag == qn("w:bookmarkStart"):
                    previous = element.get(qn("w:id"))
                    active.setdefault(previous, []).append(str(counter))
                    element.set(qn("w:id"), str(counter))
                    counter += 1
                elif element.tag == qn("w:bookmarkEnd"):
                    previous = element.get(qn("w:id"))
                    if not active.get(previous):
                        raise ThesisError("Template has an unmatched bookmark end")
                    element.set(qn("w:id"), active[previous].pop())
            if any(active.values()):
                raise ThesisError("Template has an unmatched bookmark start")
    return PairedComposer(document)

def compose_frontmatter(body, config, profile, blind=False):
    from docx import Document
    from docx.enum.section import WD_SECTION_START
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls
    from docx.shared import Pt
    front = Document()
    if profile.get("reference_doc"):
        front.styles.element[:] = copy.deepcopy(list(body.styles.element))
        for attr in ("page_width", "page_height", "orientation", "left_margin", "right_margin", "top_margin", "bottom_margin",
                     "footer_distance", "header_distance"):
            setattr(front.sections[0], attr, getattr(body.sections[0], attr))
        theme = next((rel.target_part for rel in body.part.rels.values() if rel.reltype == RT.THEME), None)
        if theme is not None:
            front.part.part_related_by(RT.THEME)._blob = theme.blob
    configure_styles(front, profile)
    front.sections[0].different_first_page_header_footer = True
    subtitle = front.add_paragraph("本科毕业论文（设计）" if config["degree"] == "bachelor" else
                                   ("硕士" if config["degree"] == "master" else "博士") + "学位论文", "Subtitle")
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title = front.add_paragraph(config["title"], "Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if not profile.get("reference_doc"):
        subtitle.paragraph_format.space_before = Pt(78)
        subtitle.runs[0].font.size = Pt(18)
        title.paragraph_format.space_before = Pt(54)
        title.paragraph_format.space_after = Pt(80)
        title.paragraph_format.line_spacing = 1.4
        title.runs[0].font.size = Pt(22)
        title.runs[0].bold = True
    info = config.get("frontmatter", {})
    for label, key in [("作者", "author"), ("学号", "student_id"), ("学院", "college"), ("专业", "major"), ("指导教师", "supervisor"), ("日期", "date")]:
        if info.get(key) and not (blind and key in {"author", "supervisor", "student_id"}):
            front.add_paragraph(label + "：" + str(info[key])).alignment = WD_ALIGN_PARAGRAPH.CENTER
    if profile.get("status") != "confirmed":
        front.add_paragraph("格式草稿　学校规范尚未确认").alignment = WD_ALIGN_PARAGRAPH.CENTER
    section = front.add_section(WD_SECTION_START.NEW_PAGE)
    section.different_first_page_header_footer = False
    section._sectPr.append(parse_xml('<w:pgNumType ' + nsdecls("w") + ' w:fmt="upperRoman" w:start="1"/>'))
    section.footer.is_linked_to_previous = False
    section.footer.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    section.footer.paragraphs[0]._p.append(parse_xml('<w:r ' + nsdecls("w") + '><w:fldChar w:fldCharType="begin"/></w:r>'))
    section.footer.paragraphs[0]._p.append(parse_xml('<w:r ' + nsdecls("w") + '><w:instrText> PAGE </w:instrText></w:r>'))
    section.footer.paragraphs[0]._p.append(parse_xml('<w:r ' + nsdecls("w") + '><w:fldChar w:fldCharType="end"/></w:r>'))
    for heading, key in [("摘 要", "abstract_zh"), ("Abstract", "abstract_en")]:
        if info.get(key):
            front.add_heading(heading, 1).alignment = WD_ALIGN_PARAGRAPH.CENTER
            for para in info[key].split("\n\n"):
                front.add_paragraph(para)
            keywords = info.get(key.replace("abstract", "keywords"))
            if keywords:
                label, separator = ("关键词　", "；") if key.endswith("zh") else ("Keywords  ", ", ")
                paragraph = front.add_paragraph()
                paragraph.add_run(label).bold = True
                paragraph.add_run(separator.join(keywords) if isinstance(keywords, list) else keywords)
            front.add_page_break()
    toc_title = front.add_heading("目 录", 0)
    toc_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if not profile.get("reference_doc"):
        toc_title.runs[0].font.size = Pt(16)
        toc_title.runs[0].bold = True
    paragraph = front.add_paragraph()
    paragraph._p.append(parse_xml('<w:r ' + nsdecls("w") + '><w:fldChar w:fldCharType="begin"/></w:r>'))
    paragraph._p.append(parse_xml('<w:r ' + nsdecls("w") + '><w:instrText xml:space="preserve"> TOC \\o "1-3" \\h \\z \\u </w:instrText></w:r>'))
    paragraph._p.append(parse_xml('<w:r ' + nsdecls("w") + '><w:fldChar w:fldCharType="separate"/></w:r>'))
    paragraph.add_run("目录待 Word 更新")
    paragraph._p.append(parse_xml('<w:r ' + nsdecls("w") + '><w:fldChar w:fldCharType="end"/></w:r>'))
    section = front.add_section(WD_SECTION_START.NEW_PAGE)
    section.different_first_page_header_footer = False
    section._sectPr.append(parse_xml('<w:pgNumType ' + nsdecls("w") + ' w:fmt="decimal" w:start="1"/>'))
    if profile.get("format", {}).get("header_text"):
        section.header.is_linked_to_previous = False
        header = section.header.paragraphs[0]
        header.text = profile["format"]["header_text"]
        header.alignment = WD_ALIGN_PARAGRAPH.CENTER
        header.runs[0].font.size = Pt(9)
    section.footer.is_linked_to_previous = False
    section.footer.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    page_field = parse_xml('<w:p ' + nsdecls("w") + '>' + field_xml("PAGE", "1") + '</w:p>')
    for child in list(page_field):
        section.footer.paragraphs[0]._p.append(child)
    composer = paired_composer(front)
    composer.append(body)
    return composer.doc

def compose_skeleton(body, template):
    from docx import Document
    master = Document(template)
    markers = [p for p in master.paragraphs if p.text.strip() == "{{THESIS_BODY}}"]
    if len(markers) != 1:
        raise ThesisError("School skeleton needs exactly one standalone {{THESIS_BODY}} paragraph")
    marker = markers[0]._p
    index = master.element.body.index(marker)
    master.element.body.remove(marker)
    composer = paired_composer(master)
    composer.insert(index, body)
    return composer.doc

def inspect_docx(path):
    with ZipFile(path) as archive:
        document = ET.fromstring(safe_zip_read(archive, "word/document.xml"))
        styles = ET.fromstring(safe_zip_read(archive, "word/styles.xml"))
        text = "\n".join("".join(p.itertext()) for p in document.findall(".//w:p", NS))
        instructions = [n.text or "" for n in document.findall(".//w:instrText", NS)]
        instructions += [n.get(W + "instr", "") for n in document.findall(".//w:fldSimple", NS)]
        unsafe_fields = re.findall(r"\b(?:DDEAUTO|DDE|INCLUDETEXT|INCLUDEPICTURE|LINK|MACROBUTTON)\b", " ".join(instructions), re.I)
        style_map = {node.get(W + "styleId"): node for node in styles.findall("w:style", NS)}
        def outline_level(style_id, seen=None):
            seen = set() if seen is None else seen
            if style_id in seen or style_id not in style_map:
                return 9
            seen.add(style_id)
            style = style_map[style_id]
            level = style.find("w:pPr/w:outlineLvl", NS)
            if level is not None:
                return int(level.get(W + "val", "9"))
            parent = style.find("w:basedOn", NS)
            return outline_level(parent.get(W + "val"), seen) if parent is not None else 9
        headings = 0
        for paragraph in document.findall(".//w:p", NS):
            direct = paragraph.find("w:pPr/w:outlineLvl", NS)
            applied = paragraph.find("w:pPr/w:pStyle", NS)
            level = int(direct.get(W + "val", "9")) if direct is not None else outline_level(applied.get(W + "val") if applied is not None else None)
            headings += level < 9
        markers = re.findall(r"\{\{[^}]+\}\}|\*\*[^*]+\*\*|\\(?:frac|begin|end)\s*\{", text)
        comments = [n for n in archive.namelist() if n.startswith("word/comments")]
        tracked = len(document.findall(".//w:ins", NS)) + len(document.findall(".//w:del", NS))
        externals = []
        for name in archive.namelist():
            if name.endswith(".rels"):
                root = ET.fromstring(safe_zip_read(archive, name))
                externals.extend(n.attrib.get("Target") for n in root if n.attrib.get("TargetMode") == "External")
        return {"headings": headings, "outline_levels": len(styles.findall(".//w:outlineLvl", NS)),
                "toc_fields": sum(bool(re.match(r"\s*TOC\b", s)) for s in instructions), "ref_fields": sum(bool(re.match(r"\s*REF\b", s)) for s in instructions),
                "seq_fields": sum("SEQ " in s for s in instructions), "math_nodes": len(document.findall(".//m:oMath", NS)),
                "tables": len(document.findall(".//w:tbl", NS)), "media": len([n for n in archive.namelist() if n.startswith("word/media/")]),
                "raw_markers": markers, "comment_parts": comments, "tracked_changes": tracked, "external_relationships": externals,
                "active_field_types": unsafe_fields, "macro_parts": [n for n in archive.namelist() if "vbaproject" in n.lower()],
                "toc_placeholder": "目录待 Word 更新" in text, "text": text}

def build(project, output_format="docx", *, output=None, render=False, dry_run=False, blind=False):
    if output_format not in {"docx", "latex", "pdf"}:
        raise ThesisError("Supported formats: docx, pdf, latex")
    if project.config.get("source_of_truth") == "word":
        raise ThesisError("Word is the source of truth; export/reconcile Word edits before regenerating")
    destination = project.path(output or ("output/thesis.tex" if output_format == "latex" else "output/thesis.docx"))
    if output_format == "pdf" and destination.suffix == ".pdf":
        destination = destination.with_suffix(".docx")
    manifest_path = project.path("state/build-manifest.json")
    previous = read_config(manifest_path) if manifest_path.exists() else {}
    if destination.exists():
        old = previous.get("outputs", {}).get(project.relative(destination))
        if not old or old != sha256(destination):
            raise ThesisError("Output was edited or is not managed by this build; preserve/reconcile it or choose a new output path")
    profile_path = project.path(project.config.get("school_profile", "requirements/school-profile.yaml"))
    profile = read_config(profile_path)
    validate(profile, SCHOOL_SCHEMA)
    if profile.get("conflicts"):
        raise ThesisError("Resolve school profile conflicts before building", 1)
    if dry_run:
        return {"output": project.relative(destination), "format": output_format, "dry_run": True,
                "school_compliance": profile.get("status", "unconfirmed")}
    config = copy.deepcopy(project.config)
    ast, paths, details = manuscript_ast(project, "latex" if output_format == "latex" else "docx",
                                         profile.get("format"), config.get("frontmatter") if output_format != "latex" else None)
    destination.parent.mkdir(parents=True, exist_ok=True)
    arguments = ["--from=json", "--standalone", "--number-sections"]
    bibliography = project.path("sources/bibliography.bib")
    if bibliography.exists() and bibliography.read_text(encoding="utf-8").strip():
        arguments += ["--citeproc", "--bibliography=" + str(bibliography), "--metadata=reference-section-title:参考文献",
                      "--metadata=lang:zh-CN"]
        csl = profile.get("citation_style")
        if csl:
            stylesheet = STYLES.get(csl) or project.path(csl)
            details["csl_sha256"] = sha256(stylesheet)
            arguments += ["--csl=" + str(stylesheet)]
    else:
        csl = None
    references = profile.get("reference_doc")
    if references and output_format != "latex":
        arguments += ["--reference-doc=" + str(project.path(references))]
    if output_format == "latex":
        arguments += ["--to=latex", "--variable=documentclass:ctexbook"]
        text, warning = invoke_pandoc(arguments, json.dumps(ast, ensure_ascii=False), project.root)
        atomic_write(destination, text)
    else:
        try:
            from docx import Document
        except ImportError as error:
            raise ThesisError("DOCX build needs documents extra", 3) from error
        fd, temporary = tempfile.mkstemp(suffix=".docx", dir=destination.parent)
        os.close(fd)
        try:
            arguments += ["--to=docx", "--output=" + temporary]
            _, warning = invoke_pandoc(arguments, json.dumps(ast, ensure_ascii=False), project.root)
            failed_math = [line.strip() for line in warning.splitlines() if "Could not convert TeX math" in line]
            if failed_math:
                raise ThesisError("Cannot build editable Word equation. Correct the TeX math before rebuilding:\n"
                                  + "\n".join(failed_math))
            body = Document(temporary)
            configure_styles(body, profile)
            configure_body_layout(body, profile)
            skeleton = profile.get("template")
            document = compose_skeleton(body, project.path(skeleton)) if skeleton else compose_frontmatter(body, config, profile, blind)
            # Keep the quantity and unit together in running text, leaving equations and field instructions intact.
            quantity = re.compile(r"(?<=\d) (?=(?:[kMGmμµnu]?(?:m|g|s|Pa|N|W|J|Hz|V|A|L|mol|K|rad)|°C)(?![a-zA-Z]))")
            if not skeleton:
                for para in document.element.body.xpath(".//w:p"):
                    runs = para.xpath("./w:r/w:t")
                    for i, node in enumerate(runs):
                        # Pandoc can put Latin units in the next run of a Chinese paragraph.
                        value = node.text or ""
                        tail = (runs[i+1].text or "") if i+1 < len(runs) and value.endswith(" ") else ""
                        node.text = quantity.sub("\u00a0", value + tail)[:len(value)]
            if blind:
                document.core_properties.author = ""
                document.core_properties.last_modified_by = ""
                # Names in the manuscript/school skeleton need human review; no indiscriminate deletion.
            document.save(temporary)
            os.replace(temporary, destination)
        except PermissionError as error:
            raise ThesisError("Word output is locked; close it or choose a new output filename") from error
        finally:
            Path(temporary).unlink(missing_ok=True)
    inputs = {project.relative(path): sha256(path) for path in paths + [project.config_path, profile_path]}
    for name in ["evidence/results.jsonl", "evidence/formulas.jsonl", "evidence/assets.jsonl", "sources/bibliography.bib"]:
        if project.path(name).exists():
            inputs[name] = sha256(project.path(name))
    for name in [profile.get("template"), profile.get("reference_doc"), csl if csl not in STYLES else None]:
        if name:
            inputs[name] = sha256(project.path(name))
    def image_inputs(node):
        if isinstance(node, dict):
            if node.get("t") == "Image":
                name = node["c"][2][0]
                inputs[name] = sha256(project.path(name))
            for value in node.values():
                image_inputs(value)
        elif isinstance(node, list):
            for value in node:
                image_inputs(value)
    image_inputs(ast)
    manifest = {"built_at": now(), "format": output_format, "docx": project.relative(destination), "inputs": inputs,
                "outputs": {project.relative(destination): sha256(destination)}, "details": details,
                "school_compliance": "pending_visual_and_substantive_review", "citation_style": csl or "pandoc-default-unconfirmed",
                "warnings": warning, "fields_updated": False, "render": {"status": "not_run"}, "blind_review": blind,
                "page_review": {"status": "not_run"}}
    if output_format != "latex":
        pdf_key = project.relative(destination.with_suffix(".pdf"))
        if previous.get("docx") == manifest["docx"]:
            manifest["previous_pdf_sha256"] = previous.get("outputs", {}).get(pdf_key, previous.get("previous_pdf_sha256"))
        structure = inspect_docx(destination)
        structure.pop("text")
        manifest["structure"] = structure
    write_json(manifest_path, manifest)
    if render or output_format == "pdf":
        return render_latest(project)
    return manifest

def render_latest(project):
    path = project.path("state/build-manifest.json")
    if not path.exists():
        raise ThesisError("Build a DOCX before rendering")
    manifest = read_config(path)
    docx = project.path(manifest["docx"])
    if docx.suffix != ".docx":
        raise ThesisError("Word renderer requires DOCX; LaTeX can be compiled with an external ctex engine", 3)
    if sha256(docx) != manifest["outputs"].get(manifest["docx"]):
        raise ThesisError("DOCX changed after build; reconcile or explicitly adopt its edits first")
    structure = inspect_docx(docx)
    if structure["active_field_types"] or structure["macro_parts"]:
        raise ThesisError("Document contains active external/macro fields; replace them with retained static evidence before automated rendering")
    if os.name != "nt" or not shutil.which("powershell"):
        raise ThesisError("Word COM renderer unavailable; retain DOCX and update fields/render in Word externally", 3)
    pdf = docx.with_suffix(".pdf")
    if pdf.exists() and manifest["outputs"].get(project.relative(pdf), manifest.get("previous_pdf_sha256")) != sha256(pdf):
        raise ThesisError("PDF is unmanaged or was edited; choose a new output path")
    report_path = project.path("reviews/word-render.json")
    report_path.unlink(missing_ok=True)
    job = project.path("state/word-render-job.json")
    write_json(job, {"docx": str(docx), "pdf": str(pdf), "report": str(report_path)})
    helper = Path(__file__).with_name("word_render.ps1")
    try:
        process = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-File", str(helper), "-JobPath", str(job)],
                                 capture_output=True, timeout=120)
    except subprocess.TimeoutExpired as error:
        raise ThesisError("Word render timed out; inspect its private automation instance and job report before retrying", 3) from error
    result = read_config(report_path) if report_path.exists() else {"status": "fail", "error": process.stderr.decode(errors="replace")}
    if process.returncode or not pdf.is_file():
        result = {"status": "fail", "error": result.get("error") or "No current PDF from Word"}
    manifest["render"] = result
    manifest["fields_updated"] = result.get("fields_updated", False)
    manifest["outputs"][manifest["docx"]] = sha256(docx)
    if result["status"] == "pass":
        manifest["outputs"][project.relative(pdf)] = sha256(pdf)
        manifest["pdf"] = project.relative(pdf)
    manifest["page_review"] = {"status": "not_run"}
    structure = inspect_docx(docx)
    structure.pop("text")
    manifest["structure"] = structure
    write_json(path, manifest)
    if result["status"] != "pass":
        raise ThesisError("Word render failed: " + str(result.get("error")), 3)
    return manifest

def adopt_render(project, request):
    """Explicitly reconcile an externally edited/rendered document with retained review provenance."""
    required = {"docx", "pdf", "engine", "reviewer", "method", "note", "log", "fields_updated"}
    if not required.issubset(request) or request.get("fields_updated") is not True:
        raise ThesisError("External render adoption needs engine, actual reviewer/method/note, retained log and fields_updated=true")
    from pypdf import PdfReader
    docx, pdf, log = [project.path(request[name]) for name in ["docx", "pdf", "log"]]
    if not all(p.is_file() for p in [docx, pdf, log]):
        raise ThesisError("Retain the actual DOCX, PDF and render log")
    structure = inspect_docx(docx)
    structure.pop("text")
    if not structure["toc_fields"] or structure["toc_placeholder"]:
        raise ThesisError("External DOCX still has missing/unupdated TOC")
    pages = len(PdfReader(pdf).pages)
    if not pages:
        raise ThesisError("External PDF has no pages")
    manifest_path = project.path("state/build-manifest.json")
    manifest = read_config(manifest_path)
    manifest.update(docx=project.relative(docx), pdf=project.relative(pdf), fields_updated=True,
                    structure=structure, page_review={"status": "not_run"},
                    render={"status": "pass", "mode": "external-reviewed", "pages": pages,
                            "reviewed_at": now(), **request, "log_sha256": sha256(log)})
    manifest["outputs"] = {project.relative(docx): sha256(docx), project.relative(pdf): sha256(pdf), project.relative(log): sha256(log)}
    write_json(manifest_path, manifest)
    return manifest

def render_pages(project, *, dpi=100):
    manifest = read_config(project.path("state/build-manifest.json"))
    if not manifest.get("pdf"):
        raise ThesisError("No rendered PDF available", 3)
    pdf = project.path(manifest["pdf"])
    if sha256(pdf) != manifest["outputs"].get(manifest["pdf"]):
        raise ThesisError("PDF changed; render/reconcile it before page review")
    from importlib.util import find_spec
    if not 50 <= dpi <= 300:
        raise ThesisError("Page render DPI must be 50..300")
    folder = project.path("reviews/pages/" + sha256(pdf)[:12])
    folder.mkdir(parents=True, exist_ok=True)
    if find_spec("pypdfium2") and find_spec("PIL"):
        import pypdfium2 as pdfium
        engine = "PDFium"
        with pdfium.PdfDocument(pdf) as rendered:
            for index, page in enumerate(rendered, 1):
                page.render(scale=dpi / 72).to_pil().save(folder / f"page-{index}.png")
                page.close()
    else:
        engine = "Poppler"
        binary = shutil.which("pdftoppm")
        if not binary:
            raise ThesisError("Install pypdfium2 and Pillow or Poppler pdftoppm", 3)
        completed = subprocess.run([binary, "-png", "-r", str(dpi), str(pdf), str(folder / "page")], capture_output=True, timeout=120)
        if completed.returncode or b"Syntax Error" in completed.stderr:
            raise ThesisError("PDF page render failed: " + completed.stderr[:500].decode(errors="replace"), 3)
    from pypdf import PdfReader
    images = sorted(folder.glob("page-*.png"), key=lambda p: int(p.stem.split("-")[-1]))
    if not images or len(images) != len(PdfReader(pdf).pages):
        raise ThesisError("Rendered page count differs from PDF")
    result = {"status": "rendered_needs_review", "pdf_sha256": sha256(pdf), "engine": engine, "dpi": dpi,
              "pages": [{"page": i, "image": project.relative(p), "sha256": sha256(p)} for i, p in enumerate(images, 1)]}
    write_json(project.path("reviews/page-review.json"), result)
    return result

def record_page_review(project, review):
    manifest_path = project.path("state/build-manifest.json")
    manifest = read_config(manifest_path)
    expected = read_config(project.path("reviews/page-review.json"))
    if review.get("pdf_sha256") != expected["pdf_sha256"] or not review.get("reviewer"):
        raise ThesisError("Page review needs current PDF hash and named reviewer")
    if not manifest.get("pdf") or sha256(project.path(manifest["pdf"])) != expected["pdf_sha256"]:
        raise ThesisError("PDF is stale")
    pages = review.get("pages", [])
    if (not pages or {p["page"] for p in pages} != {p["page"] for p in expected["pages"]} or
            len(pages) != len(expected["pages"]) or manifest.get("render", {}).get("pages", len(pages)) != len(pages)):
        raise ThesisError("Review every rendered page exactly once")
    for image in expected["pages"]:
        if sha256(project.path(image["image"])) != image["sha256"]:
            raise ThesisError("Page image changed since rendering")
    for item in pages:
        if item.get("verdict") not in {"pass", "fail"} or not item.get("note"):
            raise ThesisError("Each page needs a verdict and a concrete observation")
    review = copy.deepcopy(review)
    review["reviewed_at"] = now()
    review["status"] = "pass" if all(p["verdict"] == "pass" for p in pages) else "fail"
    write_json(project.path("reviews/page-review.completed.json"), review)
    manifest["page_review"] = review
    write_json(manifest_path, manifest)
    return review

def audit_latest(project, findings):
    path = project.path("state/build-manifest.json")
    if not path.exists():
        findings.add("document-not-built", "No build manifest")
        return
    manifest = read_config(path)
    details = manifest.get("details", {})
    if "chapters" in details and details["chapters"] != [project.relative(p) for p in project.chapter_files()]:
        findings.add("document-snapshot-stale", "Manuscript chapter list changed")
    if manifest.get("citation_style") in STYLES and details.get("csl_sha256") != sha256(STYLES[manifest["citation_style"]]):
        findings.add("document-snapshot-stale", "Bundled CSL changed")
    for name, expected in {**manifest["inputs"], **manifest["outputs"]}.items():
        actual = project.path(name)
        if not actual.exists() or sha256(actual) != expected:
            findings.add("document-snapshot-stale", name)
    if not manifest.get("fields_updated"):
        findings.add("word-fields-not-updated", "A TOC field alone does not establish valid page numbers")
    if manifest.get("render", {}).get("status") != "pass":
        findings.add("document-not-rendered", manifest.get("render"))
    if manifest.get("page_review", {}).get("status") != "pass":
        findings.add("page-review-pending", "Inspect all rendered pages: formulas, captions, tables, headers, page numbers, blanks")
    if manifest.get("citation_style") == "pandoc-default-unconfirmed":
        findings.add("citation-format-unconfirmed", "Supply a verified school/standard CSL and review rendered entries")
    target = project.path(manifest["docx"])
    if target.exists() and target.suffix == ".docx":
        structure = inspect_docx(target)
        findings.coverage["document_structure"] = {k: v for k, v in structure.items() if k != "text"}
        if not structure["headings"] or not structure["outline_levels"]:
            findings.add("word-outline-missing", "Use native heading styles with outline levels")
        if not structure["toc_fields"] or structure["toc_placeholder"]:
            findings.add("toc-cache-pending", "TOC missing or its placeholder remains")
        if structure["raw_markers"]:
            findings.add("raw-markup-in-document", structure["raw_markers"])
        if structure["comment_parts"] or structure["tracked_changes"]:
            findings.add("unresolved-document-revisions", structure["comment_parts"])
        if manifest.get("blind_review"):
            from docx import Document
            document = Document(target)
            identities = [str(v) for k, v in project.config.get("frontmatter", {}).items() if k in {"author", "student_id", "supervisor"} and v]
            scan = structure["text"] + " ".join(p.text for s in document.sections for part in [s.header, s.footer, s.first_page_header, s.first_page_footer] for p in part.paragraphs)
            if any(value in scan for value in identities) or document.core_properties.author or document.core_properties.last_modified_by:
                findings.add("blind-review-identity-remains", "Author identity remains in content, header/footer, or metadata")
