"""Chinese database exports. Keep record positions and provider metadata for manual checks."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .documents import invoke_pandoc
from .storage import ThesisError, sha256


def library_records(filename):
    path = Path(filename)
    digest = sha256(path)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        text = path.read_text(encoding="gb18030")
    formats = {".ris": "ris", ".bib": "bibtex", ".xml": "endnotexml", ".json": "csljson"}
    if path.suffix.lower() in formats or text.lstrip().startswith("TY  -"):
        fmt = formats.get(path.suffix.lower(), "ris")
        raw, _ = invoke_pandoc(["--from=" + fmt, "--to=csljson"], text)
        entries = json.loads(raw)
    else:
        # EndNote tagged text and RefWorks exports use different tag dictionaries.
        entries = []
        tags = {"%T": "title", "%J": "container-title", "%X": "abstract", "%R": "DOI",
                "%U": "URL", "%V": "volume", "%N": "issue", "%P": "page", "%K": "keyword",
                "T1": "title", "JF": "container-title", "JO": "container-title", "AB": "abstract",
                "DO": "DOI", "UL": "URL", "VO": "volume", "IS": "issue", "SP": "page", "K1": "keyword"}
        item = None
        for line in text.splitlines():
            parts = line.strip().split(maxsplit=1)
            if len(parts) != 2:
                continue
            tag, value = parts
            if tag in {"%0", "RT"}:
                item = {"type": value, "author": []}
                entries.append(item)
            elif item is not None:
                if tag in {"%A", "A1", "AU"}:
                    item["author"].extend({"literal": v.strip()} for v in re.split("[;；]", value) if v.strip())
                elif tag in {"%D", "YR"} and (year := re.search(r"\d{4}", value)):
                    item["issued"] = {"date-parts": [[int(year.group())]]}
                elif tag in tags:
                    key = tags[tag]
                    item[key] = (item.get(key, "") + " " + value).strip()
                elif tag == "OP" and item.get("page"):
                    item["page"] += "-" + value
    if not entries:
        raise ThesisError("No records parsed. Export RIS, BibTeX, CSL JSON, EndNote XML/tagged or RefWorks text.")
    records = []
    for index, item in enumerate(entries, 1):
        if not item.get("title"):
            raise ThesisError(f"Missing title in {path.name}, entry {index}")
        authors = [a.get("literal") or " ".join(filter(None, [a.get("family"), a.get("given")]))
                   for a in item.get("author", [])]
        date = item.get("issued", {}).get("date-parts") or [[]]
        records.append({"id": f"{digest}:{index}", "export_file": path.name, "entry": index,
                        "title": item["title"], "doi": item.get("DOI"), "authors": authors,
                        "venue": item.get("container-title"), "year": date[0][0] if date[0] else None,
                        "volume": item.get("volume"), "issue": item.get("issue"), "pages": item.get("page"),
                        "type": item.get("type"), "abstract": item.get("abstract"), "landing_url": item.get("URL"),
                        "keywords": item.get("keyword", "")})
    return records, digest
