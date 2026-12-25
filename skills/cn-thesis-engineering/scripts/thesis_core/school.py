"""Inspect a Word template without applying sample formatting as school policy."""
from __future__ import annotations

import re
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET

from .documents import NS, inspect_docx
from .ingest import safe_zip_read
from .storage import ThesisError, sha256


# Adapted from ZyhSechub/chinese-thesis-workbench-skill, scripts/docx/analyze_docx.py.
# Copyright (c) 2026 Zyhsec. MIT license in THIRD_PARTY_NOTICES.md.
def ooxml_text(element: ET.Element) -> str:
    parts = []
    for node in element.iter():
        local = node.tag.rsplit("}", 1)[-1]
        if local == "t":
            parts.append(node.text or "")
        elif local == "tab":
            parts.append("\t")
        elif local == "br":
            parts.append("\n")
    return re.sub(r"\s+", " ", "".join(parts)).strip()


def w_attr(element: ET.Element | None, name: str, default: str = "") -> str:
    if element is None:
        return default
    return element.attrib.get(f"{{{NS['w']}}}{name}", default)


def inspect_template(filename):
    path = Path(filename)
    if path.suffix.lower() != ".docx":
        raise ThesisError("Template inspection needs a DOCX file")
    structure = inspect_docx(path)
    structure.pop("text")
    sections, styles, stories = [], [], []
    with ZipFile(path) as archive:
        document = ET.fromstring(safe_zip_read(archive, "word/document.xml"))
        for index, section in enumerate(document.findall(".//w:sectPr", NS), 1):
            margins = section.find("w:pgMar", NS)
            size = section.find("w:pgSz", NS)
            page = section.find("w:pgNumType", NS)
            geometry = {key: round(int(value) * 25.4 / 1440, 2)
                        for node, keys in ((margins, ["left", "right", "top", "bottom", "header", "footer"]),
                                           (size, ["w", "h"]))
                        for key in keys if (value := w_attr(node, key))}
            sections.append({"section": index, "mm": geometry, "page_format": w_attr(page, "fmt"),
                             "page_start": w_attr(page, "start"), "first_page_distinct": section.find("w:titlePg", NS) is not None})
        for name in sorted(archive.namelist()):
            if re.fullmatch(r"word/(header|footer)\d+\.xml", name):
                part = ET.fromstring(safe_zip_read(archive, name))
                stories.append({"part": name, "sample": ooxml_text(part)[:240],
                                "fields": [n.text for n in part.findall(".//w:instrText", NS)]})
        definitions = ET.fromstring(safe_zip_read(archive, "word/styles.xml"))
        for style in definitions.findall("w:style", NS):
            if w_attr(style, "type") != "paragraph":
                continue
            font = style.find("w:rPr/w:rFonts", NS)
            size = w_attr(style.find("w:rPr/w:sz", NS), "val")
            spacing = style.find("w:pPr/w:spacing", NS)
            styles.append({"id": w_attr(style, "styleId"), "name": w_attr(style.find("w:name", NS), "val"),
                           "base": w_attr(style.find("w:basedOn", NS), "val"), "cjk_font": w_attr(font, "eastAsia"),
                           "latin_font": w_attr(font, "ascii"), "size_pt": int(size) / 2 if size else None,
                           "line_rule": w_attr(spacing, "lineRule"), "line": w_attr(spacing, "line")})
    markers = sum(ooxml_text(p) == "{{THESIS_BODY}}" for p in document.findall("./w:body/w:p", NS))
    return {"status": "observed", "source": path.name, "sha256": sha256(path), "body_markers": markers,
            "sections": sections, "styles": styles, "headers_footers": stories, "structure": structure,
            "scope": "Explicit style values only. Check inherited styles, direct formatting and official requirements separately."}
