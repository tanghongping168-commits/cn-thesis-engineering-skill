"""Small, composable CLI. Structured inputs are data, never shell instructions."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .storage import Project, ThesisError, init_project, read_config, write_json

def parser():
    cli = argparse.ArgumentParser(prog="cn-thesis", description="Evidence-first Chinese engineering thesis tooling")
    cli.add_argument("--project", default=".", help="Thesis workspace root")
    cli.add_argument("--config", help="Config path, confined to project root")
    cli.add_argument("--report", help="Save command result as project-relative JSON")
    sub = cli.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor")
    sub.add_parser("template-inspect").add_argument("file")
    cmd = sub.add_parser("init")
    cmd.add_argument("--title", required=True)
    cmd.add_argument("--degree", choices=["bachelor", "master", "doctor"], default="bachelor")
    cmd.add_argument("--type", choices=["engineering-design", "experimental", "simulation", "software"], default="engineering-design")
    cmd.add_argument("--dry-run", action="store_true")
    sub.add_parser("status")
    cmd = sub.add_parser("stage")
    cmd.add_argument("name")
    cmd.add_argument("status")
    cmd.add_argument("--note", required=True)
    cmd.add_argument("--evidence", nargs="*", default=[])
    sub.add_parser("refresh")
    sub.add_parser("recover", help="Roll forward a validated interrupted ledger journal; inspect any write.lock first")
    cmd = sub.add_parser("ingest")
    cmd.add_argument("file")
    cmd.add_argument("--origin", choices=["measurement", "simulation", "design_assumption", "literature", "synthetic_example"], default="literature")
    cmd.add_argument("--role", choices=["paper", "standard", "task_book", "data", "code", "template", "note"], default="paper")
    cmd.add_argument("--access", choices=["metadata", "abstract", "full_text", "raw_data", "secondary"], default="full_text")
    cmd.add_argument("--citekey")
    cmd.add_argument("--title")
    cmd.add_argument("--dry-run", action="store_true")
    cmd = sub.add_parser("record", help="Validate and upsert one JSON/YAML evidence record")
    cmd.add_argument("file")
    cmd = sub.add_parser("review", help="Record actual review of one current target")
    cmd.add_argument("file")
    cmd = sub.add_parser("card")
    cmd.add_argument("source_id")
    cmd = sub.add_parser("plan")
    cmd.add_argument("--dry-run", action="store_true")
    cmd = sub.add_parser("compute")
    cmd.add_argument("formula_id")
    cmd.add_argument("--decimals", type=int, default=2)
    cmd.add_argument("--result-id")
    cmd = sub.add_parser("sensitivity")
    cmd.add_argument("formula_id")
    cmd.add_argument("--variable", required=True)
    cmd.add_argument("--values", nargs="+", required=True)
    cmd.add_argument("--output")
    sub.add_parser("recalculate").add_argument("--dry-run", action="store_true")
    cmd = sub.add_parser("import-results")
    cmd.add_argument("file")
    cmd.add_argument("--source", required=True)
    cmd.add_argument("--run", required=True)
    cmd.add_argument("--origin", choices=["measurement", "simulation"], required=True)
    cmd.add_argument("--decimals", type=int, default=3)
    cmd = sub.add_parser("symbolic")
    cmd.add_argument("left")
    cmd.add_argument("right")
    cmd.add_argument("--variables", nargs="+", required=True)
    cmd = sub.add_parser("engineering-check")
    cmd.add_argument("file")
    cmd = sub.add_parser("uncertainty")
    cmd.add_argument("file")
    cmd = sub.add_parser("doi")
    cmd.add_argument("citekey")
    cmd = sub.add_parser("literature-search", help="Discover public scholarly candidates by topic")
    cmd.add_argument("--query", action="append", required=True, help="Public search terms; repeat for Chinese and English variants")
    cmd.add_argument("--sources", default="openalex,crossref", help="openalex,openalex-zh,semantic,crossref,arxiv,local,references,citations")
    cmd.add_argument("--library", action="append", default=[], help="Local export file. Use --sources local for offline work")
    cmd.add_argument("--concept", action="append", default=[], help="Repeat for concept groups, e.g. 悬臂梁|cantilever beam")
    cmd.add_argument("--seed", help="OpenAlex W identifier for references and citations")
    cmd.add_argument("--limit", type=int, default=10, help="Results per query and source (1–50)")
    cmd = sub.add_parser("fetch-pdf")
    cmd.add_argument("url")
    cmd.add_argument("--citekey")
    cmd.add_argument("--title")
    cmd = sub.add_parser("citation-check")
    cmd.add_argument("source_id")
    cmd.add_argument("--quote", required=True)
    cmd.add_argument("--locator", required=True)
    cmd.add_argument("--claim")
    cmd = sub.add_parser("audit")
    cmd.add_argument("--scope", choices=["evidence", "calculation", "writing", "document", "all"], default="all")
    cmd.add_argument("--strict", action="store_true")
    cmd = sub.add_parser("build")
    cmd.add_argument("--format", choices=["docx", "pdf", "latex"], default="docx")
    cmd.add_argument("--output")
    cmd.add_argument("--render", action="store_true")
    cmd.add_argument("--blind", action="store_true")
    cmd.add_argument("--dry-run", action="store_true")
    sub.add_parser("render")
    cmd = sub.add_parser("pages")
    cmd.add_argument("--dpi", type=int, default=100)
    cmd = sub.add_parser("page-review")
    cmd.add_argument("file")
    cmd = sub.add_parser("adopt-render")
    cmd.add_argument("file")
    cmd = sub.add_parser("deliver")
    cmd.add_argument("--output", default="output/delivery.zip")
    cmd.add_argument("--draft", action="store_true")
    for name in ["asset-request", "protocol", "revise"]:
        cmd = sub.add_parser(name)
        cmd.add_argument("file")
    cmd = sub.add_parser("plot")
    cmd.add_argument("file")
    for option in ["x", "y", "title", "origin", "x-unit", "y-unit"]:
        cmd.add_argument("--" + option, required=True)
    cmd.add_argument("--mode", choices=["line", "scatter"], default="line")
    cmd.add_argument("--y-lower", help="CSV column containing the lower bounds")
    cmd.add_argument("--y-upper", help="CSV column containing the upper bounds")
    cmd.add_argument("--interval-label", help="Meaning of the plotted bounds")
    cmd.add_argument("--group")
    cmd.add_argument("--x-label")
    cmd.add_argument("--y-label")
    cmd.add_argument("--embedded", action="store_true", help="Use adjacent manuscript caption and source note")
    cmd.add_argument("--depends-on", nargs="*", default=[])
    cmd = sub.add_parser("table")
    cmd.add_argument("--title")
    cmd.add_argument("result_ids", nargs="+")
    cmd.add_argument("--output", required=True)
    cmd = sub.add_parser("schemas")
    cmd.add_argument("--output", default="assets/schemas")
    return cli

def dispatch(args):
    root = Path(args.project).resolve()
    if args.command == "template-inspect":
        from .school import inspect_template
        return inspect_template(args.file)
    if args.command == "init":
        return init_project(root, args.title, args.degree, args.type, dry_run=args.dry_run)
    if args.command == "doctor":
        from .capabilities import doctor
        project = Project(root, args.config) if (root / (args.config or "thesis.yaml")).exists() else None
        return doctor(project)
    if args.command == "literature-search":
        from .literature_search import search
        project = Project(root, args.config) if args.config or (root / "thesis.yaml").exists() else None
        return search(args.query, args.sources, args.limit, project=project, libraries=args.library,
                      concepts=args.concept, seed=args.seed)
    if args.command == "schemas":
        from .contracts import PREFIXES, PROJECT_SCHEMA, SCHOOL_SCHEMA, schema
        destination = (root / args.output).resolve()
        if not destination.is_relative_to(root):
            raise ThesisError("Schema output escapes project root")
        for kind in PREFIXES:
            write_json(destination / f"{kind}.schema.json", schema(kind))
        write_json(destination / "project.schema.json", PROJECT_SCHEMA)
        write_json(destination / "school-profile.schema.json", SCHOOL_SCHEMA)
        return {"status": "exported", "path": str(destination)}
    project = Project(root, args.config)
    command = args.command
    if command == "fetch-pdf":
        from .ingest import fetch_pdf
        return fetch_pdf(project, args.url, args.citekey, args.title)
    if command == "citation-check":
        from .citations import check_excerpt
        return check_excerpt(project, args.source_id, args.locator, args.quote, args.claim)
    if command == "status":
        from .workflow import resume
        rows = project.records()
        return {"project": project.config, "counts": {kind: sum(r["kind"] == kind for r in rows.values()) for kind in sorted({r["kind"] for r in rows.values()})},
                "stale": project.freshness(rows), "checkpoint": read_config(project.path("state/checkpoint.json")),
                "workflow": resume(project)}
    if command == "stage":
        from .workflow import set_stage
        return set_stage(project, args.name, args.status, args.note, args.evidence)
    if command == "refresh":
        return project.refresh()
    if command == "recover":
        return project.recover()
    if command == "ingest":
        from .ingest import ingest
        return ingest(project, args.file, origin=args.origin, role=args.role, access=args.access, title=args.title,
                      citekey=args.citekey, dry_run=args.dry_run)
    if command == "record":
        return project.put(read_config(args.file))
    if command == "review":
        value = read_config(args.file)
        return project.review(**value)
    if command == "card":
        from .ingest import source_card
        return source_card(project, args.source_id)
    if command == "plan":
        from .writing import plan
        return plan(project, dry_run=args.dry_run)
    if command == "compute":
        from .science import compute
        return compute(project, args.formula_id, decimal_places=args.decimals, result_id=args.result_id)
    if command == "sensitivity":
        from .science import sensitivity
        return sensitivity(project, args.formula_id, args.variable, args.values, args.output)
    if command == "recalculate":
        from .science import recalculate
        return recalculate(project, dry_run=args.dry_run)
    if command == "import-results":
        from .results import import_results
        return import_results(project, args.file, args.source, args.run, args.origin, decimals=args.decimals)
    if command == "symbolic":
        from .science import symbolic_equal
        return symbolic_equal(args.left, args.right, args.variables)
    if command == "engineering-check":
        from .science import check_engineering_case
        return check_engineering_case(read_config(args.file))
    if command == "uncertainty":
        from .science import propagate_uncertainty
        return propagate_uncertainty(read_config(args.file))
    if command == "doi":
        from .citations import verify_doi
        return verify_doi(project, args.citekey)
    if command == "audit":
        from .audit import audit
        return audit(project, args.scope, strict=args.strict)
    if command == "build":
        from .documents import build
        return build(project, args.format, output=args.output, render=args.render, dry_run=args.dry_run, blind=args.blind)
    if command == "render":
        from .documents import render_latest
        return render_latest(project)
    if command == "pages":
        from .documents import render_pages
        return render_pages(project, dpi=args.dpi)
    if command == "page-review":
        from .documents import record_page_review
        return record_page_review(project, read_config(args.file))
    if command == "adopt-render":
        from .documents import adopt_render
        return adopt_render(project, read_config(args.file))
    if command == "deliver":
        from .delivery import deliver
        return deliver(project, args.output, draft=args.draft)
    if command in {"asset-request", "protocol", "revise"}:
        from .writing import missing_asset, run_protocol, revise
        value = read_config(args.file)
        return {"asset-request": missing_asset, "protocol": run_protocol}[command](project, value) if command != "revise" else revise(project, **value)
    if command == "plot":
        from .assets import plot_csv
        return plot_csv(project, args.file, x=args.x, y=args.y, title=args.title, origin=args.origin,
                        x_unit=args.x_unit, y_unit=args.y_unit, dependencies=args.depends_on,
                        mode=args.mode, y_lower=args.y_lower, y_upper=args.y_upper,
                        interval_label=args.interval_label, group=args.group, x_label=args.x_label,
                        y_label=args.y_label, embedded=args.embedded)
    if command == "table":
        from .assets import result_table
        return result_table(project, args.result_ids, args.output, args.title)
    raise ThesisError("Unknown command")

def main(argv=None):
    for stream in [sys.stdout, sys.stderr]:
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = parser().parse_args(argv)
    try:
        result = dispatch(args)
        if args.report:
            root = Path(args.project).resolve()
            path = (root / args.report).resolve()
            if not path.is_relative_to(root):
                raise ThesisError("Report path escapes project root")
            write_json(path, result)
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        if result.get("status") in {"fail", "mismatch"}:
            return 1
        if result.get("status") == "blocked":
            return 3
        return 0
    except ThesisError as error:
        print(json.dumps({"status": "error", "message": str(error), "exit_code": error.code}, ensure_ascii=False), file=sys.stderr)
        return error.code
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as error:
        print(json.dumps({"status": "error", "message": f"Invalid input or inaccessible file: {error}", "exit_code": 2}, ensure_ascii=False), file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
