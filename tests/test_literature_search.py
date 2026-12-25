from io import BytesIO
import json
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from thesis_core import literature_search
from thesis_core.cli import main
from thesis_core.storage import read_config, write_json


OPENALEX = {"meta": {"count": 99}, "results": [{
    "id": "https://openalex.org/W1", "display_name": "Inverter control", "doi": "https://doi.org/10.1234/TEST",
    "authorships": [{"author": {"display_name": "Wei Li"}}], "publication_year": 2023,
    "primary_location": {"version": "publishedVersion", "pdf_url": "https://example.org/full.pdf",
                         "source": {"display_name": "Engineering Journal"}},
    "abstract_inverted_index": {"pressure": [3], "A": [0], "notes": [2], "study": [1]},
    "biblio": {"volume": "5", "issue": "2", "first_page": "128", "last_page": "138"},
}]}

CROSSREF = {"message": {"total-results": 1, "items": [{
    "DOI": "10.1234/test", "title": ["Heat control"], "author": [{"given": "Wei", "family": "Li"}],
    "published": {"date-parts": [[2024, 4]]}, "type": "journal-article", "page": "129–139",
    "URL": "https://doi.org/10.1234/test", "abstract": "<jats:p>Heat &amp; cooling</jats:p>",
}]}}

ARXIV = b"""<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom"
                  xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/">
<opensearch:totalResults>1</opensearch:totalResults>
<entry><id>https://arxiv.org/abs/2301.00042v2</id><title>Heat pressure inverter</title>
<author><name>Wei Li</name></author><summary>Converter operation</summary>
<published>2023-01-01T00:00:00Z</published><updated>2023-02-01T00:00:00Z</updated>
<arxiv:doi>10.1234/test</arxiv:doi><link title="pdf" href="https://arxiv.org/pdf/2301.00042v2" />
</entry></feed>"""


def test_cli_preserves_source_versions_and_rank(project, monkeypatch, capsys):
    calls = []

    def fetch(request, timeout):
        url = urlsplit(request.full_url)
        calls.append((url.hostname, parse_qs(url.query)))
        if url.hostname == "api.openalex.org":
            assert request.get_header("Authorization") == "Bearer test-key"
            return BytesIO(json.dumps(OPENALEX).encode())
        if url.hostname == "api.crossref.org":
            assert request.get_header("Authorization") is None
            return BytesIO(json.dumps(CROSSREF).encode())
        return BytesIO(ARXIV)

    monkeypatch.setattr(literature_search, "urlopen", fetch)
    monkeypatch.setenv("OPENALEX_API_KEY", "test-key")
    code = main(["--project", str(project.root), "literature-search", "--query", "heat pressure inverter",
                 "--query", "换热器 压降", "--sources", "openalex,crossref,arxiv", "--limit", "1"])
    assert code == 0
    stdout = capsys.readouterr().out
    report = json.loads(stdout)
    assert report == read_config(project.path(report["report_path"]))
    assert "test-key" not in stdout and "测试工程" not in stdout
    assert len(calls) == 5
    assert calls[0][1]["search"] == ["heat pressure inverter"]
    assert calls[3][1]["query.bibliographic"] == ["换热器 压降"]
    assert calls[4][1]["search_query"] == ['(all:"heat" AND all:"pressure" AND all:"inverter") OR (all:"换热器" AND all:"压降")']
    assert report["status"] == "completed"
    assert report["bibliographic_identity"] == "not_verified"
    assert report["content_support"] == "not_checked"
    assert report["requests"][0]["truncated"] is True
    assert len(report["requests"][0]["response_sha256"]) == 64
    preprint, doi_group = report["candidates"]
    assert preprint["identity"] == "arxiv:2301.00042v2"
    assert preprint["records"][0]["version"] == "v2"
    assert preprint["records"][0]["related_publication"]["doi"] == "10.1234/test"
    assert doi_group["identity"] == "doi:10.1234/test"
    openalex, _, crossref, _ = doi_group["records"]
    assert openalex["abstract"] == "A study notes pressure"
    assert openalex["access"] == "abstract"
    assert openalex["version"] == "publishedVersion"
    assert openalex["first_page"] == "128" and crossref["pages"] == "129–139"
    assert crossref["abstract"] == "Heat & cooling"
    assert openalex["query_matches"][0]["matched_terms"] == ["inverter", "pressure"]
    assert crossref["query_matches"][0]["matched_terms"] == ["heat"]
    assert project.records("source") == {}


def test_openalex_work_doi_remains_distinct_from_preprint_version(tmp_path, monkeypatch, capsys):
    response = {"meta": {"count": 1}, "results": [{**OPENALEX["results"][0],
        "display_name": "管壳式换热器流动压降的计算", "primary_location": {"version": "submittedVersion"}}]}
    monkeypatch.setattr(literature_search, "urlopen", lambda *args, **kwargs: BytesIO(json.dumps(response).encode()))
    assert main(["--project", str(tmp_path), "literature-search", "--query", "换热器 压降", "--sources", "openalex"]) == 0
    preprint, = json.loads(capsys.readouterr().out)["candidates"]
    assert preprint["identity"] == "openalex:https://openalex.org/W1"
    record, = preprint["records"]
    assert record["doi"] is None
    assert record["provider_work_doi"] == "https://doi.org/10.1234/TEST"
    assert record["query_matches"][0]["matched_terms"] == ["压降", "换热器"]


def test_failures_distinct_from_empty_in_standalone_search(tmp_path, monkeypatch, capsys):
    def fetch(request, timeout):
        if "openalex" in request.full_url:
            raise HTTPError(request.full_url, 429, "limited", None, None)
        if "crossref" in request.full_url:
            return BytesIO(b'{"message":{"total-results":0,"items":[]}}')
        return BytesIO(b"<html>Invalid reply</html>")

    monkeypatch.setattr(literature_search, "urlopen", fetch)
    base = ["--project", str(tmp_path), "literature-search", "--query", "heat transfer"]
    for sources, expected_status, expected_code in [("crossref", "completed", 0),
                                                     ("openalex,crossref", "partial", 0),
                                                     ("openalex,arxiv", "fail", 1)]:
        assert main([*base, "--sources", sources]) == expected_code
        report = json.loads(capsys.readouterr().out)
        assert report["status"] == expected_status
        assert report["candidates"] == []
        assert ("report_path" in report) is False
        if expected_status == "fail":
            assert report["requests"][0]["error"] == "HTTP 429"
            assert report["requests"][1]["status"] == "error"


def test_network_disabled_and_query_validation_prevent_requests(project, monkeypatch, capsys):
    project.config["tools"]["network"] = "disabled"
    write_json(project.config_path, project.config)

    def unexpected_request(*args, **kwargs):
        raise AssertionError("A network request was not expected")

    monkeypatch.setattr(literature_search, "urlopen", unexpected_request)
    base = ["--project", str(project.root), "literature-search", "--query"]
    assert main([*base, "heat transfer"]) == 3
    assert "Network is disabled" in capsys.readouterr().err
    assert main([*base, "...", "--limit", "0"]) == 2
    assert "public-topic queries" in capsys.readouterr().err
