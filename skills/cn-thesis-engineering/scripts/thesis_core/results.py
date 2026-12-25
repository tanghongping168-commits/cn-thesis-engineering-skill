"""Import actual measurement/simulation values with row-level raw-file provenance."""
from __future__ import annotations

import csv
from decimal import Decimal, InvalidOperation

from .science import display_value
from .storage import ThesisError, sha256

def import_results(project, filename, source_id, run_id, origin, *, decimals=3):
    if origin not in {"measurement", "simulation"}:
        raise ThesisError("Raw result import origin must be measurement or simulation")
    records = project.records()
    source, run = records.get(source_id), records.get(run_id)
    if not source or source["kind"] != "source" or source["origin_kind"] != origin or source.get("access_level") != "raw_data":
        raise ThesisError("Import needs a matching raw-data source")
    if not run or run["kind"] != "run" or run["execution"] != "pass" or not run["files"]:
        raise ThesisError("Import needs an actually executed run with retained log/evidence files")
    stale = project.freshness(records)
    if source_id in stale or run_id in stale:
        raise ThesisError("Source/run is stale", 1)
    path = project.path(filename)
    if not source["files"] or sha256(path) != source["files"][0]["sha256"]:
        raise ThesisError("CSV does not match the registered raw source")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows or not all({"title", "value", "unit"} <= row.keys() for row in rows):
        raise ThesisError("CSV needs title,value,unit columns and at least one row")
    for index, row in enumerate(rows, 1):
        try:
            if not Decimal(row["value"] or "").is_finite() or not row["title"] or not row["unit"]:
                raise InvalidOperation
            row["display"] = display_value(row["value"], decimals)
        except InvalidOperation as error:
            raise ThesisError(f"Row {index} needs title, finite value and unit") from error
    result = []
    for index, row in enumerate(rows, 1):
        result.append(project.put({"kind": "result", "title": row["title"], "origin_kind": origin,
                                   "raw_value": row["value"], "unit": row["unit"], "formula_id": None, "run_id": run_id,
                                   "inputs": {}, "checks": {"raw_row": "pass", "model": "not_run"}, "support": "partial",
                                   "display": {"value": row["display"], "decimal_places": decimals, "rounding": "ROUND_HALF_UP"},
                                   "depends_on": [source_id, run_id], "files": [filename],
                                   "raw_locator": {"path": filename, "data_row": index, "value_column": "value", "unit_column": "unit"}}))
    return {"status": "imported", "results": result}
