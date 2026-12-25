"""Bibliography parsing and metadata checks; content support is reviewed separately."""
from __future__ import annotations

import json
import re
from urllib.parse import quote
from urllib.request import Request, urlopen

from .storage import ThesisError, now, sha256, write_json, read_config


def check_excerpt(project, source_id, locator, quote, claim_id=None):
    """Find a literal passage at one locator. Never infer support from a text hit."""
    from unicodedata import normalize
    rows = project.records()
    source = rows.get(source_id, {})
    if source.get("access_level") != "full_text" or source_id in project.freshness(rows):
        raise ThesisError("Use a current full-text source with retained extraction")
    if not quote.strip() or not source.get("metadata", {}).get("extraction"):
        raise ThesisError("A nonempty excerpt and locatable extraction are required")
    extraction = project.path(source["metadata"]["extraction"]).with_suffix(".json")
    content = read_config(extraction)
    if content["source_sha256"] != source["files"][0]["sha256"]:
        raise ThesisError("Extraction does not correspond to this source")
    if claim_id and source_id not in rows.get(claim_id, {}).get("evidence_ids", []):
        raise ThesisError("Claim does not cite the requested source")
    def compact(text):
        return re.sub(r"\s+", "", normalize("NFC", text))
    passage = compact(next((block["text"] for block in content["blocks"] if block["locator"] == locator), ""))
    excerpt = compact(quote)
    position = passage.find(excerpt)
    report = {"checked_at": now(), "source_id": source_id, "source_sha256": content["source_sha256"],
              "citekey": source.get("citekey"), "locator": locator, "claim_id": claim_id,
              "claim": rows[claim_id]["text"] if claim_id else None,
              "status": "located" if position >= 0 else "mismatch", "excerpt": quote,
              "context": passage[max(0, position - 55):position + len(excerpt) + 55] if position >= 0 else "",
              "content_support": "needs_review", "identity": source["authenticity"]}
    import hashlib
    key = hashlib.sha256((content["source_sha256"] + locator + quote + str(claim_id)).encode()).hexdigest()[:12]
    write_json(project.path(f"reviews/excerpt-{source_id}-{key}.json"), report)
    return report

def bibliography(project):
    try:
        import bibtexparser
    except ImportError as error:
        raise ThesisError("Install documents extra for BibTeX parsing", 3) from error
    path = project.path("sources/bibliography.bib")
    text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    parser = bibtexparser.bparser.BibTexParser(common_strings=True)
    database = bibtexparser.loads(text, parser=parser)
    entries = {}
    duplicates = []
    for item in database.entries:
        key = item["ID"]
        if key in entries:
            duplicates.append(key)
        entries[key] = item
    # A failed parse must not silently turn a nonempty bibliography into zero checked entries.
    if text.strip() and not entries:
        raise ThesisError("Nonempty bibliography yielded no entries; repair BibTeX")
    return entries, duplicates

def normalize_doi(value):
    value = value.strip().lower()
    return re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", value)

def normalized_title(value):
    return re.sub(r"[\W_]+", "", value.lower().replace("{", "").replace("}", ""))

def verify_doi(project, citekey, *, timeout=20):
    if project.config.get("tools", {}).get("network") == "disabled":
        raise ThesisError("Network is disabled in thesis.yaml", 3)
    entries, _ = bibliography(project)
    if citekey not in entries or not entries[citekey].get("doi"):
        raise ThesisError("Citekey needs a DOI in bibliography.bib")
    entry = entries[citekey]
    doi = normalize_doi(entry["doi"])
    request = Request("https://api.crossref.org/works/" + quote(doi, safe=""),
                      headers={"User-Agent": "cn-thesis-engineering/0.2 (bibliographic verification)"})
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(4 * 1024 * 1024)
        metadata = json.loads(raw)["message"]
    except Exception as error:
        raise ThesisError(f"DOI service unavailable; identity remains unverified: {error}", 3) from error
    differences = []
    if normalize_doi(metadata.get("DOI", "")) != doi:
        differences.append("doi")
    actual_title = " ".join(metadata.get("title", []))
    if normalized_title(entry.get("title", "")) != normalized_title(actual_title):
        differences.append("title")
    actual_years = {str(v["date-parts"][0][0]) for k, v in metadata.items()
                    if k in {"published", "published-print", "published-online", "issued"} and v.get("date-parts")}
    if entry.get("year") and entry["year"] not in actual_years:
        differences.append("year")
    for field, name in (("volume", "volume"), ("number", "issue"), ("pages", "page")):
        if entry.get(field) and metadata.get(name) and normalized_title(entry[field]) != normalized_title(metadata[name]):
            differences.append(field)
    if any("retract" in item.get("type", "").lower() for item in metadata.get("update-to", [])):
        differences.append("retraction_notice")
    expected_authors = entry.get("author", "")
    actual_authors = metadata.get("author", [])
    # Author spelling/order is not reduced to a title match; require reading the returned metadata.
    report = {"checked_at": now(), "citekey": citekey, "doi": doi, "service": "Crossref",
              "status": "mismatch" if differences else "metadata_match_needs_author_review",
              "differences": differences, "expected_author": expected_authors, "actual_authors": actual_authors,
              "actual_title": actual_title, "actual_years": sorted(actual_years), "metadata": metadata,
              "bibliography_sha256": sha256(project.path("sources/bibliography.bib")),
              "content_support": "not_checked"}
    # Citekeys are data, never filesystem components.
    import hashlib
    path = project.path("reviews/doi-" + hashlib.sha256(citekey.encode()).hexdigest()[:12] + ".json")
    write_json(path, report)
    return report

def citation_keys(text):
    """Pandoc citation spans; ignore code and math, preserve Chinese numeric intervals."""
    try:
        from markdown_it import MarkdownIt
    except ImportError as error:
        raise ThesisError("Markdown parsing needs documents extra", 3) from error
    keys = []
    for token in MarkdownIt().parse(text):
        if token.type != "inline":
            continue
        for child in token.children or []:
            if child.type == "text":
                # Dollar math is removed before citation extraction. [1, 3] is never a citekey.
                plain = re.sub(r"\$\$.*?\$\$|\$[^$\n]+\$", "", child.content, flags=re.S)
                for span in re.findall(r"\[[^\]\n]*@[^\]\n]*\]", plain):
                    keys.extend(re.findall(r"@([\w:.#$%&+?<>~/-]+)", span))
    return list(dict.fromkeys(keys))
