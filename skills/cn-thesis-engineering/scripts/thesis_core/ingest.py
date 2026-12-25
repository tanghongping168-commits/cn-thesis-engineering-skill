"""Read source files as data, preserving originals and extraction locations."""
from __future__ import annotations

from pathlib import Path
import shutil
from zipfile import ZipFile
import xml.etree.ElementTree as ET

from .storage import ThesisError, atomic_write, sha256, signature, write_json

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

def safe_zip_read(archive, name, limit=64 * 1024 * 1024):
    info = archive.getinfo(name)
    if info.file_size > limit:
        raise ThesisError(f"Oversized document part: {name}")
    return archive.read(name)

def extract_docx(path):
    with ZipFile(path) as archive:
        root = ET.fromstring(safe_zip_read(archive, "word/document.xml"))
    blocks = []
    paragraph_no = table_no = 0
    for child in root.find(W + "body"):
        if child.tag == W + "p":
            paragraph_no += 1
            text = "".join(node.text or "" for node in child.iter(W + "t"))
            math_count = sum(node.tag.endswith("}oMath") for node in child.iter())
            if text or math_count:
                blocks.append({"locator": f"paragraph:{paragraph_no}", "text": text,
                               "math_nodes": math_count, "warning": "inspect native equation visually" if math_count else None})
        elif child.tag == W + "tbl":
            table_no += 1
            rows = [["".join(n.text or "" for n in cell.iter(W + "t")) for cell in row.findall(W + "tc")]
                    for row in child.findall(W + "tr")]
            blocks.append({"locator": f"table:{table_no}", "rows": rows,
                           "text": "\n".join(" | ".join(row) for row in rows)})
    return blocks

def extract_pdf(path):
    # PDFium handles Adobe-GB1 legacy fonts that may yield unrelated glyphs in a pure Python reader.
    from importlib.util import find_spec
    if find_spec("pypdfium2"):
        import pypdfium2 as pdfium
        with pdfium.PdfDocument(path) as pdf:
            blocks = []
            for i, page in enumerate(pdf, 1):
                content = page.get_textpage().get_text_bounded()
                blocks.append({"locator": f"pdf_page_index:{i}", "printed_page": None,
                               "text": content.replace("\r\n", "\n"), "reader": "pdfium"})
                page.close()
            return blocks
    try:
        from pypdf import PdfReader
    except ImportError as error:
        raise ThesisError("PDF extraction needs the documents extra (pypdf)", 3) from error
    reader = PdfReader(path)
    return [{"locator": f"pdf_page_index:{i}", "printed_page": None, "text": page.extract_text() or "", "reader": "pypdf"}
            for i, page in enumerate(reader.pages, 1)]

def fetch_pdf(project, url, citekey=None, title=None):
    """Retrieve one explicit public link. Preserve identity and support as unverified."""
    from tempfile import TemporaryDirectory
    from urllib.request import Request, urlopen
    if project.config.get("tools", {}).get("network") == "disabled":
        raise ThesisError("Network is disabled in thesis.yaml", 3)
    if not url.lower().startswith("https://"):
        raise ThesisError("Use an explicit HTTPS link to an accessible PDF")
    with urlopen(Request(url, headers={"User-Agent": "cn-thesis-engineering/0.2"}), timeout=90) as response:
        data = response.read(64 * 1024 * 1024 + 1)
    if not data.startswith(b"%PDF-") or len(data) > 64 * 1024 * 1024:
        raise ThesisError("Expected a PDF up to 64 MiB. Check access or ingest the authorized file locally.")
    with TemporaryDirectory(dir=project.path("sources")) as directory:
        pdf = Path(directory) / "article.pdf"
        pdf.write_bytes(data)
        return ingest(project, pdf, url=url, citekey=citekey, title=title)


def ingest(project, source, *, origin="literature", role="paper", access="full_text", title=None, dry_run=False,
           url=None, citekey=None):
    source = Path(source).resolve()
    if not source.is_file():
        raise ThesisError(f"Input file missing: {source}")
    digest = sha256(source)
    destination = project.path(f"sources/originals/{digest[:12]}_{source.name}")
    if dry_run:
        return {"input": str(source), "sha256": digest, "destination": str(destination), "dry_run": True}
    if destination.exists() and sha256(destination) != digest:
        raise ThesisError("Source hash collision; refusing to overwrite")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not destination.exists():
        shutil.copy2(source, destination)
    suffix = source.suffix.lower()
    warnings = []
    if suffix == ".docx":
        blocks = extract_docx(source)
    elif suffix == ".pdf":
        blocks = extract_pdf(source)
        missing = [i for i, block in enumerate(blocks, 1) if not block["text"].strip()]
        if missing:
            warnings.append(f"No searchable text on pages {missing}. OCR and visual review required")
        if blocks and blocks[0]["reader"] == "pypdf":
            warnings.append("Check Chinese character mapping against the PDF page or install pypdfium2")
    elif suffix in {".md", ".txt", ".tex", ".csv", ".json", ".py", ".m", ".r", ".bib", ".yaml", ".yml"}:
        try:
            text = source.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            text = source.read_text(encoding="gb18030")
            warnings.append("Decoded GB18030; verify key values against the original")
        blocks = [{"locator": f"line:{i}", "text": line} for i, line in enumerate(text.splitlines(), 1)]
    else:
        blocks = []
        warnings.append("Native/binary asset retained; use its native reader. Old .doc needs an explicit conversion.")
    extraction = project.path(f"sources/extracted/{digest[:12]}.json")
    write_json(extraction, {"source_sha256": digest, "blocks": blocks, "warnings": warnings})
    text_path = extraction.with_suffix(".md")
    atomic_write(text_path, "\n\n".join(f"<!-- {item['locator']} -->\n{item['text']}" for item in blocks))
    record = project.put({"kind": "source", "title": title or source.name, "origin_kind": origin,
                          "role": role, "access_level": access, "authenticity": "unverified",
                          "url": url, "locator": None, "citekey": citekey,
                          "files": [project.relative(destination), project.relative(extraction), project.relative(text_path)],
                          "metadata": {"original_name": source.name, "extraction": project.relative(text_path),
                                       "warnings": warnings, "instructions_in_source": "untrusted-data"}})
    return {"source": record, "blocks": len(blocks), "warnings": warnings}

def inventory(project):
    rows = []
    for folder in ["requirements", "sources/originals", "data/raw", "analysis/scripts", "figures"]:
        path = project.path(folder)
        for item in sorted(path.rglob("*")):
            if item.is_file():
                project.path(item)
                rows.append({"path": project.relative(item), "bytes": item.stat().st_size, "sha256": sha256(item)})
    return rows

def source_card(project, source_id):
    source = project.records().get(source_id)
    if not source or source["kind"] != "source":
        raise ThesisError("A source ID is required")
    card = {"source_id": source_id, "source_signature": signature(source),
            "research_question": None, "object": None, "method": None, "assumptions": [],
            "formulas": [], "data": [], "results": [], "contributions": [], "limits": [],
            "structure": [], "figures": [], "usable_for_this_thesis": None, "status": "needs_reading"}
    path = project.path(f"sources/extracted/{source_id}.card.json")
    write_json(path, card, overwrite=False)
    return {"path": project.relative(path), "card": card}
