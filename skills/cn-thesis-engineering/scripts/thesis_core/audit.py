"""Independent gates with explicit coverage; no empty or structural-only submission PASS."""
from __future__ import annotations

from decimal import Decimal
import re

from .storage import ThesisError, now, read_config, sha256, signature, validate, write_json

class Findings:
    def __init__(self):
        self.items = []
        self.coverage = {}

    def add(self, code, detail, target=None, severity="error"):
        self.items.append({"severity": severity, "code": code, "target": target, "detail": detail})

def closure(key, rows, seen=None):
    seen = set() if seen is None else seen
    if key in seen or key not in rows:
        return seen
    seen.add(key)
    for parent in rows[key]["depends_on"]:
        closure(parent, rows, seen)
    return seen

def reviews_for(target, dimension, rows, stale):
    return [r for r in rows.values() if r["kind"] == "review" and r["target_id"] == target
            and r["dimension"] == dimension and r["id"] not in stale
            and r["target_signature"] == signature(rows[target])]

def reviewed(target, dimension, rows, stale):
    candidates = reviews_for(target, dimension, rows, stale)
    # A later failing review supersedes an earlier pass. Record IDs are monotone.
    return bool(candidates and max(candidates, key=lambda r: int(r["id"].split("-")[1]))["verdict"] == "pass")

def evidence_gate(project, rows, stale, findings):
    sources = [r for r in rows.values() if r["kind"] == "source"]
    claims = [r for r in rows.values() if r["kind"] == "claim"]
    findings.coverage.update(sources=len(sources), claims=len(claims), core_claims=sum(c["core"] for c in claims))
    if not sources:
        findings.add("empty-sources", "No source evidence checked")
    if not claims or not any(c["core"] for c in claims):
        findings.add("empty-core-claims", "No core claims registered; a ledger-only PASS would be invalid")
    for source in sources:
        if source["authenticity"] != "verified" or not reviewed(source["id"], "identity", rows, stale):
            findings.add("source-identity-unverified", "Need source identity review with original locator", source["id"])
        if not source["files"] and not source.get("url"):
            findings.add("source-without-artifact", "Source needs retained original or resolvable URL", source["id"])
        if source["role"] == "standard":
            check = source.get("metadata", {}).get("standard_verification", {})
            if not all(check.get(k) for k in ["status", "checked_at", "official_url", "applicability"]) or not reviewed(source["id"], "standard", rows, stale):
                findings.add("standard-status-unverified", "Verify current edition/replacement and school applicability", source["id"])
    for claim in claims:
        key = claim["id"]
        parents = claim["evidence_ids"] + claim["result_ids"]
        if not parents:
            findings.add("claim-without-evidence", claim["text"], key)
        if any(parent not in rows for parent in parents):
            findings.add("dangling-claim-evidence", parents, key)
        if claim["core"] and claim["support"] not in {"supported", "conditional"}:
            findings.add("unsupported-core-claim", claim["support"], key)
        if claim["core"] and not reviewed(key, "support", rows, stale):
            findings.add("claim-support-unreviewed", "Existence of a real source is insufficient", key)
        for source_id in claim["evidence_ids"]:
            src = rows.get(source_id, {})
            if claim["core"] and src.get("role") == "paper" and src.get("access_level") != "full_text":
                findings.add("core-paper-needs-original", source_id, key)
        if any(rows.get(k, {}).get("kind") != "result" for k in claim["result_ids"]):
            findings.add("invalid-result-binding", claim["result_ids"], key)
        ancestry = closure(key, rows) - {key}
        origins = {rows[parent].get("origin_kind") for parent in ancestry}
        if "synthetic_example" in origins and claim["origin_kind"] != "synthetic_example":
            findings.add("synthetic-origin-laundering", "Synthetic evidence must remain explicitly synthetic", key)
        if claim["core"] and ("synthetic_example" in origins or claim["origin_kind"] == "synthetic_example"):
            findings.add("synthetic-not-submittable", "Demonstration fixtures cannot be submitted as real thesis evidence", key)
        if "design_assumption" in origins and (claim["support"] != "conditional" or not claim["conditions"].strip()):
            findings.add("assumption-claim-overreach", "Assumption-derived claims need conditions and conditional support", key)
        if claim["origin_kind"] == "measurement" and not any(rows[p].get("role") == "data" and rows[p].get("origin_kind") == "measurement" for p in ancestry):
            findings.add("measurement-without-raw-data", "No measurement source in dependency closure", key)
    for row in rows.values():
        if row["kind"] == "gap" and row["status"] == "open":
            findings.add("open-evidence-gap", row["description"], row["id"])
        if row["kind"] == "revision" and row["status"] in {"open", "conflict"}:
            findings.add("unresolved-revision", row["comment"], row["id"])
        if row["kind"] == "asset" and row["status"] != "final":
            findings.add("unfinished-asset", row["purpose"], row["id"])
        if row["kind"] == "asset" and row.get("ai_generated") and row["asset_type"] != "schematic":
            findings.add("invalid-ai-asset", "Generated imagery cannot stand in for data or engineering drawings", row["id"])
        if row["kind"] == "asset" and row["origin_kind"] == "measurement":
            parents = closure(row["id"], rows) - {row["id"]}
            if not any(rows[p].get("role") == "data" and rows[p].get("origin_kind") == "measurement" for p in parents):
                findings.add("measured-asset-without-data-source", "Register and link raw measurement evidence", row["id"])

def calculation_gate(project, rows, stale, findings):
    from .science import checked_quantity, unit_check, display_value, formula_inputs
    results = [r for r in rows.values() if r["kind"] == "result"]
    quantitative = [r for r in rows.values() if r["kind"] == "claim" and r["quantitative"]]
    findings.coverage.update(results=len(results), quantitative_claims=len(quantitative))
    if quantitative and not results:
        findings.add("empty-results", "Quantitative claims have no result records")
    for result in results:
        key = result["id"]
        formula = rows.get(result["formula_id"])
        run = rows.get(result["run_id"])
        if result["origin_kind"] in {"measurement", "simulation"}:
            import csv
            if not run or run.get("execution") != "pass" or not run["files"]:
                findings.add("raw-result-without-execution", "Need retained actual run log", key)
            if not run or not reviewed(run["id"], "model", rows, stale):
                findings.add("raw-method-unreviewed", "Review measurement protocol/calibration or simulation validity", key)
            ancestry = closure(key, rows) - {key}
            if not any(rows[p].get("access_level") == "raw_data" and rows[p].get("origin_kind") == result["origin_kind"] for p in ancestry):
                findings.add("raw-result-without-source", result["origin_kind"], key)
            try:
                locator = result["raw_locator"]
                digest = sha256(project.path(locator["path"]))
                if not any(rows[p].get("access_level") == "raw_data" and rows[p]["files"]
                           and rows[p]["files"][0]["sha256"] == digest for p in ancestry):
                    findings.add("raw-file-mismatch", locator, key)
                if locator["data_row"] < 1:
                    raise ValueError("Data rows start at 1")
                with project.path(locator["path"]).open(encoding="utf-8-sig", newline="") as handle:
                    values = list(csv.DictReader(handle))[locator["data_row"] - 1]
                if Decimal(values[locator["value_column"]]) != Decimal(result["raw_value"]) or values[locator["unit_column"]] != result["unit"]:
                    findings.add("raw-row-mismatch", locator, key)
                units = unit_check("v", {"v": {"value": result["raw_value"], "unit": result["unit"]}}, result["unit"])
                if units["status"] != "pass":
                    findings.add("raw-result-unit-invalid", units, key)
                if display_value(result["raw_value"], result["display"]["decimal_places"]) != result["display"]["value"]:
                    findings.add("display-rounding-mismatch", result["display"], key)
            except (KeyError, IndexError, ValueError, ArithmeticError, OSError) as error:
                findings.add("raw-result-uncheckable", str(error), key)
            continue
        if not formula or formula["kind"] != "formula" or not run or run["kind"] != "run":
            findings.add("result-links-invalid", "Formula/run linkage is invalid", key)
            continue
        if run["execution"] != "pass":
            findings.add("run-not-passed", run["execution"], key)
        if result["unit"] != formula["output_unit"]:
            findings.add("result-unit-mismatch", [result["unit"], formula["output_unit"]], key)
        if formula["id"] not in run["depends_on"] or any(run["outputs"].get(k) != result[k] for k in ("unit", "raw_value")):
            findings.add("run-output-mismatch", run["id"], key)
        if not reviewed(formula["id"], "model", rows, stale):
            findings.add("model-applicability-unreviewed", "Repeated arithmetic does not validate the physical model", formula["id"])
        try:
            values = formula_inputs(formula, rows, set())
            for name in values:
                saved = result["inputs"].get(name, {})
                if any(saved.get(k) != values[name][k] for k in ("record_id", "value", "unit", "signature")):
                    findings.add("input-not-propagated", {"symbol": name, "current": values[name], "used": saved}, key)
            calculated, units = checked_quantity(formula["expression"], values, formula["output_unit"])
            if units["status"] != "pass":
                findings.add("dimension-mismatch", units, key)
                continue
            expected = Decimal(units["converted_value"])
            actual = Decimal(result["raw_value"])
            if abs(expected - actual) > abs(expected) * Decimal("1e-12"):
                findings.add("recalculation-mismatch", {"expected": str(expected), "actual": str(actual)}, key)
            if result["display"]["value"] != display_value(calculated, result["display"]["decimal_places"]):
                findings.add("display-rounding-mismatch", result["display"], key)
        except (KeyError, ValueError, ArithmeticError, ThesisError) as error:
            findings.add("calculation-uncheckable", str(error), key)

def manuscript_text(project):
    paths = project.chapter_files()
    return paths, "\n\n".join(p.read_text(encoding="utf-8-sig") for p in paths)

def writing_gate(project, rows, stale, findings):
    from .citations import bibliography, citation_keys
    paths, text = manuscript_text(project)
    findings.coverage["chapters"] = len(paths)
    if not paths or not text.strip():
        findings.add("empty-manuscript", "No manuscript checked")
        return
    entries, duplicates = bibliography(project)
    findings.coverage["bibliography_entries"] = len(entries)
    if not entries:
        findings.add("empty-bibliography", "No literature entries checked")
    for key in duplicates:
        findings.add("duplicate-citekey", key)
    anchors = {r["anchor"]: r for r in rows.values() if r["kind"] == "claim"}
    for key in re.findall(r"<!--\s*claim:(CLM-\d+)\s*-->", text):
        if key not in rows:
            findings.add("unregistered-claim-anchor", key)
    for key in citation_keys(text):
        if key not in entries:
            findings.add("missing-bibliography-entry", key)
        sources = [r for r in rows.values() if r["kind"] == "source" and r.get("citekey") == key]
        if not sources:
            findings.add("citation-not-linked-to-source", key)
        if len(sources) > 1:
            findings.add("ambiguous-citekey", key)
        if key in entries and len(sources) == 1:
            from .citations import normalized_title
            if normalized_title(entries[key].get("title", "")) != normalized_title(sources[0]["title"]):
                findings.add("citation-title-check", key, sources[0]["id"], "warning")
    for key in re.findall(r"\{\{((?:RES|FIG|TAB)-\d+)\}\}", text):
        if key not in rows:
            findings.add("unresolved-binding", key)
    for row in [r for r in rows.values() if r["kind"] == "claim"]:
        anchor = row["anchor"]
        if anchor not in text:
            findings.add("claim-anchor-missing", anchor, row["id"])
        elif text.count(anchor) != 1 or anchors[anchor]["id"] != row["id"]:
            findings.add("ambiguous-claim-anchor", anchor, row["id"])
        else:
            start, _, end = text.partition(anchor)
            before = re.split(r"\n\s*\n", start)[-1]
            paragraph = before + " " + re.split(r"\n\s*\n", end if before.strip() else end.lstrip())[0]
            for result_id in row["result_ids"]:
                if "{{" + result_id + "}}" not in paragraph:
                    findings.add("claim-result-not-in-paragraph", result_id, row["id"])
            cites = citation_keys(paragraph)
            for key in row["evidence_ids"]:
                source = rows.get(key, {})
                if source.get("role") == "paper" and source.get("citekey") not in cites:
                    findings.add("claim-citation-not-in-paragraph", key, row["id"])
        if row["quantitative"] and not row["result_ids"]:
            findings.add("quantitative-claim-without-result", row["text"], row["id"])
    # Discover candidates that were never entered in the claim ledger. This is a coverage alert, not a semantic verdict.
    for path in paths:
        for index, paragraph in enumerate(re.split(r"\n\s*\n", path.read_text(encoding="utf-8")), 1):
            if re.search(r"\d+(?:\.\d+)?\s*(?:%|万吨|kg|MPa|kW|准确率|提升|降低)", paragraph) and "<!-- claim:" not in paragraph and "{{RES-" not in paragraph:
                findings.add("unregistered-quantitative-candidate", {"file": project.relative(path), "paragraph": index, "excerpt": paragraph[:180]})
    writing = [r for r in rows.values() if r["kind"] == "review" and r["dimension"] == "writing"]
    latest = max(writing, key=lambda r: int(r["id"].split("-")[1]), default=None)
    if not latest or latest["id"] in stale or latest["verdict"] != "pass":
        findings.add("writing-review-pending", "Review argument, terminology, chapter responsibilities, bilingual abstract, and contribution scope")
    plan_path = project.path("manuscript/writing-plan.json")
    plan = read_config(plan_path) if plan_path.exists() else {}
    if plan.get("status") != "reviewed" or not all(plan.get("argument", {}).get(key) for key in
            ("problem", "research_question", "objectives", "method", "validation", "contribution_scope")):
        findings.add("argument-plan-pending", "Writing plan needs a reviewed problem-method-evidence-contribution chain")
    for key, saved in plan.get("source_signatures", {}).items():
        if key not in rows or signature(rows[key]) != saved:
            findings.add("argument-source-changed", "Recheck comparisons and contribution boundaries", key)

def school_gate(project, findings):
    from .contracts import SCHOOL_SCHEMA
    path = project.path(project.config.get("school_profile", "requirements/school-profile.yaml"))
    profile = read_config(path)
    validate(profile, SCHOOL_SCHEMA)
    if profile.get("status") != "confirmed":
        findings.add("school-profile-unconfirmed", "Draft output is allowed; school compliance is unconfirmed")
    if profile.get("conflicts"):
        findings.add("school-requirement-conflict", profile["conflicts"])
    requirements = profile.get("requirements", {})
    if not requirements:
        findings.add("empty-school-requirements", "No authoritative formatting requirements checked")
    for name, requirement in requirements.items():
        if not isinstance(requirement, dict) or not all(requirement.get(k) for k in ["source", "locator", "checked_at", "applies_to"]):
            findings.add("school-requirement-without-provenance", name)
    findings.coverage["school_requirements"] = len(requirements)

def audit(project, scope="all", *, report=None, strict=False):
    rows = project.records()
    stale = project.freshness(rows)
    findings = Findings()
    referenced = {dep for r in rows.values() for dep in r["depends_on"]}
    for key, reasons in stale.items():
        row = rows[key]
        # Keep obsolete logs in the ledger, but don't ask the author to edit historical run files.
        if (row["kind"] == "run" and row.get("method") == "bounded-arithmetic-and-pint"
                and key not in referenced and not any(s.startswith("file_changed:") for s in reasons)):
            continue
        if row["kind"] == "review" and any(int(r["id"].split("-")[1]) > int(key.split("-")[1])
                for r in reviews_for(row["target_id"], row["dimension"], rows, stale)):
            continue
        findings.add("stale-evidence", reasons, key)
    for row in rows.values():
        for dependency in row["depends_on"]:
            if dependency not in rows:
                findings.add("dangling-dependency", dependency, row["id"])
    if scope in {"evidence", "all"}:
        evidence_gate(project, rows, stale, findings)
    if scope in {"calculation", "all"}:
        calculation_gate(project, rows, stale, findings)
        if scope == "calculation" and not findings.coverage.get("results"):
            findings.add("empty-calculation-coverage", "No results checked")
    if scope in {"writing", "all"}:
        writing_gate(project, rows, stale, findings)
    if scope in {"document", "all"}:
        school_gate(project, findings)
        from .documents import audit_latest
        audit_latest(project, findings)
    blocking = [item for item in findings.items if item["severity"] == "error" or strict]
    result = {"schema_version": "1.0", "checked_at": now(), "scope": scope,
              "status": "fail" if blocking else "pass", "submission_ready": scope == "all" and not blocking,
              "coverage": findings.coverage, "findings": findings.items, "stale": stale,
              "snapshot": {"config_sha256": sha256(project.config_path), "records": {k: signature(v) for k, v in rows.items()}},
              "limitation": "Automated gates do not replace author responsibility or a school's substantive review"}
    if report:
        write_json(project.path(report), result)
    return result
