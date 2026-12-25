"""Bounded public discovery, with candidate provenance kept apart from evidence."""
from __future__ import annotations

from hashlib import sha256
from html import unescape
from http.client import HTTPException
import json
import os
import re
from unicodedata import normalize
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import uuid4
from xml.etree import ElementTree

from .citations import normalize_doi
from .storage import ThesisError, now, write_json


ENDPOINTS = {
    "openalex": "https://api.openalex.org/works",
    "crossref": "https://api.crossref.org/works",
    "arxiv": "https://export.arxiv.org/api/query",
}
for mode in ("openalex-zh", "semantic", "references", "citations"):
    ENDPOINTS[mode] = ENDPOINTS["openalex"]
ATOM = {
    "atom": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
    "os": "http://a9.com/-/spec/opensearch/1.1/",
}
RESPONSE_LIMIT = 4 * 1024 * 1024


def invert_abstract(inv_index):
    """From PyAlex, copyright (c) 2022 Jonathan de Bruin (MIT)."""
    if inv_index is not None:
        l_inv = [(w, p) for w, pos in inv_index.items() for p in pos]
        return " ".join(map(lambda x: x[0], sorted(l_inv, key=lambda x: x[1])))


def _openalex(raw):
    response = json.loads(raw)
    records = []
    for item in response["results"]:
        location = item.get("primary_location") or {}
        source = location.get("source") or {}
        biblio = item.get("biblio") or {}
        oa = item.get("best_oa_location") or {}
        version = location.get("version")
        work_doi = item.get("doi")
        doi = location.get("doi") or (work_doi if version not in {"submittedVersion", "acceptedVersion"} else None)
        records.append({
            "id": item["id"], "title": item.get("display_name"), "doi": doi, "provider_work_doi": work_doi,
            "authors": [entry["author"]["display_name"] for entry in item["authorships"]],
            "year": item.get("publication_year"), "publication_date": item.get("publication_date"),
            "venue": source.get("display_name"), "type": item.get("type"), "version": version,
            "volume": biblio.get("volume"), "issue": biblio.get("issue"),
            "first_page": biblio.get("first_page"), "last_page": biblio.get("last_page"),
            "landing_url": location.get("landing_page_url") or item["id"],
            "pdf_url": oa.get("pdf_url") or location.get("pdf_url"), "oa_license": oa.get("license"),
            "oa_version": oa.get("version"), "language": item.get("language"),
            "relevance_score": item.get("relevance_score"), "cited_by_count": item.get("cited_by_count"),
            "abstract": invert_abstract(item.get("abstract_inverted_index")),
            "provider_flags": {"is_retracted": item.get("is_retracted")},
        })
    return response["meta"]["count"], records


def _crossref(raw):
    response = json.loads(raw)["message"]
    records = []
    for item in response["items"]:
        date = (item.get("published") or item.get("issued") or {}).get("date-parts", [[]])[0]
        abstract = item.get("abstract") or ""
        records.append({
            "id": item["DOI"], "doi": item["DOI"], "title": next(iter(item.get("title", [])), None),
            "authors": [entry.get("name") or " ".join(part for part in (entry.get("given"), entry.get("family")) if part)
                        for entry in item.get("author", [])],
            "year": date[0] if date else None,
            "publication_date": "-".join([str(date[0]), *(f"{part:02d}" for part in date[1:])]) if date else None,
            "venue": next(iter(item.get("container-title", [])), None), "type": item.get("type"),
            "volume": item.get("volume"), "issue": item.get("issue"), "pages": item.get("page"),
            "article_number": item.get("article-number"), "landing_url": item.get("URL"),
            "abstract": unescape(re.sub(r"<[^>]+>", " ", abstract)),
            "provider_flags": {"update_to": item.get("update-to", [])},
        })
    return response["total-results"], records


def _arxiv(raw):
    root = ElementTree.fromstring(raw)
    total = int(root.findtext("os:totalResults", "", ATOM))
    records = []
    for entry in root.findall("atom:entry", ATOM):
        link = entry.findtext("atom:id", "", ATOM)
        arxiv_id = link.partition("/abs/")[2]
        if not arxiv_id:
            raise ValueError("arXiv response entry lacks an article identifier")
        version = re.search(r"v[0-9]+$", arxiv_id)
        date = entry.findtext("atom:published", "", ATOM)[:10]
        pdf = entry.find("atom:link[@title='pdf']", ATOM)
        records.append({
            "id": arxiv_id, "title": entry.findtext("atom:title", "", ATOM), "type": "preprint",
            "authors": [author.text for author in entry.findall("atom:author/atom:name", ATOM)],
            "year": int(date[:4]) if date else None, "publication_date": date or None,
            "updated_at": entry.findtext("atom:updated", namespaces=ATOM), "venue": "arXiv",
            "version": version.group() if version else None, "landing_url": link,
            "pdf_url": pdf.get("href") if pdf is not None else None,
            "abstract": entry.findtext("atom:summary", namespaces=ATOM),
            "related_publication": {"doi": entry.findtext("arxiv:doi", namespaces=ATOM),
                                    "journal_reference": entry.findtext("arxiv:journal_ref", namespaces=ATOM)},
        })
    return total, records


def _terms(value):
    # Keep each CJK sequence intact for substring matching without a tokenizer dependency.
    return re.findall(r"[\u3400-\u9fff]+|[^\W_\u3400-\u9fff]+", normalize("NFKC", value).lower())


def _request(provider, queries, limit, seed=None):
    headers = {"User-Agent": "cn-thesis-engineering (public scholarly topic search)"}
    if ENDPOINTS[provider] == ENDPOINTS["openalex"]:
        params = {"per_page": limit}
        if provider in {"citations", "references"}:
            params["filter"] = ("cites:" if provider == "citations" else "cited_by:") + seed
        else:
            params["search.semantic" if provider == "semantic" else "search"] = queries[0]
            if provider == "openalex-zh":
                params["filter"] = "language:zh"
        parse = _openalex
    elif provider == "crossref":
        params = {"query.bibliographic": queries[0], "rows": limit}
        parse = _crossref
    else:
        terms = [" AND ".join(f'all:"{term}"' for term in _terms(query)) for query in queries]
        params = {"search_query": " OR ".join(f"({group})" for group in terms), "max_results": limit}
        parse = _arxiv
    request = Request(ENDPOINTS[provider] + "?" + urlencode(params), headers=headers)
    if parse is _openalex and (key := os.environ.get("OPENALEX_API_KEY")):
        request.add_unredirected_header("Authorization", "Bearer " + key)
    with urlopen(request, timeout=30) as response:
        raw = response.read(RESPONSE_LIMIT + 1)
    if len(raw) > RESPONSE_LIMIT:
        raise ValueError("response exceeded 4 MiB; retry with a smaller result limit")
    total, records = parse(raw)
    if not isinstance(total, int) or total < len(records):
        raise ValueError("invalid result count in provider response")
    return total, records, sha256(raw).hexdigest()


def _candidate(provider, data, queries, request_id, rank, concepts):
    data["title"] = " ".join((data["title"] or "").split())
    data["abstract"] = " ".join((data.get("abstract") or "").split()) or None
    doi = normalize_doi(data.get("doi") or "")
    if doi and re.fullmatch(r"10\.\d{4,9}/\S+", doi):
        data["doi"] = doi
        identity = "doi:" + doi
    else:
        source = "openalex" if ENDPOINTS.get(provider) == ENDPOINTS["openalex"] else provider
        identity = f"{source}:{data['id']}"
    material = " ".join((data["title"], data["abstract"] or "", data.get("keywords") or ""))
    text = set(_terms(material))
    normalized = " ".join(_terms(material))
    data["matched_concepts"] = [group for group in concepts if any(
        (" ".join(_terms(term)) in normalized if re.search(r"[\u3400-\u9fff]", term)
         else " " + " ".join(_terms(term)) + " " in " " + normalized + " ")
        for term in group.split("|"))]
    cjk = [term for term in text if re.fullmatch(r"[\u3400-\u9fff]+", term)]
    matched = []
    for query in queries:
        terms = set(_terms(query))
        hits = sorted(term for term in terms if term in text or any(term in word for word in cjk))
        matched.append({"query": query, "matched_terms": hits, "coverage": len(hits) / len(terms)})
    data.update({"provider": provider, "request_id": request_id, "provider_rank": rank,
                 "query_matches": matched, "access": "abstract" if data["abstract"] else "metadata"})
    return identity, data


def search(queries, sources, limit, *, project=None, libraries=(), concepts=(), seed=None):
    queries = list(dict.fromkeys(query.strip() for query in queries))
    providers = list(dict.fromkeys(source.strip().lower() for source in sources.split(",")))
    if not queries or len(queries) > 6 or any(len(query) > 300 or not _terms(query) for query in queries):
        raise ThesisError("Provide 1–6 public-topic queries of 1–300 characters containing search terms")
    if libraries and "local" not in providers:
        providers.append("local")
    if any(p not in ENDPOINTS and p != "local" for p in providers) or not 1 <= limit <= 50:
        raise ThesisError("Unknown search provider or invalid result limit (1–50)")
    if "local" in providers and not libraries:
        raise ThesisError("Local search needs --library FILE")
    if any(not _terms(term) for group in concepts for term in group.split("|")):
        raise ThesisError("Use nonempty concept alternatives separated by |")
    if {"citations", "references"}.intersection(providers):
        seed = re.sub(r"^https?://openalex.org/", "", seed or "", flags=re.I).upper()
        if not re.fullmatch(r"W\d+", seed):
            raise ThesisError("Citation tracing needs --seed W... from an OpenAlex candidate")
    if project and providers != ["local"] and project.config.get("tools", {}).get("network") == "disabled":
        raise ThesisError("Network is disabled in thesis.yaml", 3)

    report = {"started_at": now(), "queries": queries, "providers": providers, "limit": limit,
              "scope": "ranked_candidates", "bibliographic_identity": "not_verified", "content_support": "not_checked",
              "requests": [], "concepts": list(concepts), "seed": seed, "candidates": []}
    work = {}
    successful = 0
    for provider in providers:
        batches = ([queries] * len(libraries) if provider == "local" else [queries]
                   if provider in {"arxiv", "citations", "references"} else [[query] for query in queries])
        for index, batch in enumerate(batches):
            request_id = len(report["requests"]) + 1
            receipt = {"id": request_id, "provider": provider, "endpoint": ENDPOINTS.get(provider, "local"), "queries": batch}
            report["requests"].append(receipt)
            try:
                if provider == "local":
                    from .library import library_records
                    records, digest = library_records(libraries[index])
                    receipt["scanned"] = len(records)
                else:
                    total, records, digest = _request(provider, batch, limit, seed)
                candidates = [_candidate(provider, record, batch, request_id, rank, concepts)
                              for rank, record in enumerate(records, 1)]
                if provider == "local":
                    candidates = [(k, r) for k, r in candidates if r["matched_concepts"] or
                                  any(m["coverage"] for m in r["query_matches"])]
                    candidates.sort(key=lambda pair: (len(pair[1]["matched_concepts"]),
                                                      max(m["coverage"] for m in pair[1]["query_matches"])), reverse=True)
                    total, candidates = len(candidates), candidates[:limit]
            except HTTPError as error:
                receipt.update(status="error", error=f"HTTP {error.code}")
                error.close()
                continue
            except (ThesisError, OSError, HTTPException, ValueError, ElementTree.ParseError, KeyError, AttributeError, TypeError, IndexError) as error:
                receipt.update(status="error", error=f"{type(error).__name__}: {error}")
                continue
            successful += 1
            receipt.update(status="ok", reported_total=total, retrieved=len(candidates),
                           truncated=total > len(candidates), response_sha256=digest)
            for identity, record in candidates:
                work.setdefault(identity, []).append(record)

    # Rank with the best match on an individual record and retain every provider record.
    def rank(members):
        coverage = max(match["coverage"] for record in members for match in record["query_matches"])
        providers_seen = {ENDPOINTS.get(record["provider"], "local") for record in members}
        best_result = min(record["provider_rank"] for record in members)
        flagged = any(record.get("provider_flags", {}).get("is_retracted") for record in members)
        return flagged, -max(len(r["matched_concepts"]) for r in members), -coverage, -len(providers_seen), best_result

    report["candidates"] = [{"identity": identity, "records": work[identity], "retraction_flag": rank(work[identity])[0]}
                            for identity in sorted(work, key=lambda value: (*rank(work[value]), value))]
    report["status"] = "fail" if not successful else "partial" if successful < len(report["requests"]) else "completed"
    if project:
        report["report_path"] = f"sources/search-logs/search-{uuid4().hex}.json"
        write_json(project.path(report["report_path"]), report)
    return report
