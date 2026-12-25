"""Versioned contracts, shared by runtime validation and exported JSON Schemas."""
VERSION = "1.0"
PREFIXES = {"source": "SRC", "assumption": "ASM", "formula": "FML", "run": "RUN",
            "result": "RES", "claim": "CLM", "asset": "FIG", "gap": "GAP",
            "revision": "REV", "review": "CHK"}
LEDGERS = {kind: kind + "s" for kind in PREFIXES}
ORIGINS = ["measurement", "simulation", "design_assumption", "literature",
           "derived_calculation", "synthetic_example"]
SUPPORT = ["supported", "conditional", "partial", "unsupported", "contradicted"]
EXECUTION = ["not_run", "pass", "fail", "blocked", "not_applicable"]
AUTHENTICITY = ["verified", "partial", "unverified", "disputed"]

def enum(values):
    return {"type": "string", "enum": values}

def schema(kind):
    properties = {
        "schema_version": {"const": VERSION}, "kind": {"const": kind},
        "id": {"type": "string", "pattern": r"^(SRC|ASM|FML|RUN|RES|CLM|FIG|TAB|GAP|REV|CHK)-[0-9]{4,}$"},
        "title": {"type": "string", "minLength": 1},
        "created_at": {"type": "string"}, "updated_at": {"type": "string"},
        "freshness": enum(["current", "stale"]),
        "depends_on": {"type": "array", "items": {"type": "string"}, "uniqueItems": True},
        "dependency_signatures": {"type": "object", "additionalProperties": {"type": "string"}},
        "files": {"type": "array", "items": {"type": "object", "required": ["path", "sha256"],
                  "properties": {"path": {"type": "string", "minLength": 1},
                                 "sha256": {"type": "string", "pattern": "^[a-f0-9]{64}$"}},
                  "additionalProperties": False}},
        "origin_kind": enum(ORIGINS), "support": enum(SUPPORT),
        "metadata": {"type": "object"},
    }
    required = ["schema_version", "kind", "id", "title", "created_at", "updated_at",
                "freshness", "depends_on", "dependency_signatures", "files"]
    specific = {
        "source": ({"authenticity": enum(AUTHENTICITY),
                    "access_level": enum(["metadata", "abstract", "full_text", "raw_data", "secondary"]),
                    "role": enum(["paper", "standard", "task_book", "data", "code", "template", "note"]),
                    "url": {"type": ["string", "null"]}, "locator": {"type": ["string", "null"]},
                    "citekey": {"type": ["string", "null"]}}, ["origin_kind", "role", "access_level", "authenticity"]),
        "assumption": ({"value": {"type": "string"}, "unit": {"type": "string"},
                        "basis": {"type": "string", "minLength": 1}, "range": {"type": ["object", "null"]}},
                       ["origin_kind", "value", "unit", "basis"]),
        "formula": ({"expression": {"type": "string", "minLength": 1},
                     "latex": {"type": "string"}, "variables": {"type": "object", "minProperties": 1},
                     "output_unit": {"type": "string"}, "assumptions": {"type": "array"}},
                    ["expression", "latex", "variables", "output_unit", "assumptions"]),
        "run": ({"execution": enum(EXECUTION), "method": {"type": "string"},
                 "environment": {"type": "object"}, "outputs": {"type": "object"}},
                ["execution", "method", "environment", "outputs"]),
        "result": ({"raw_value": {"type": "string"}, "unit": {"type": "string"},
                    "display": {"type": "object", "required": ["value", "decimal_places", "rounding"]},
                    "formula_id": {"type": ["string", "null"]}, "run_id": {"type": "string"},
                    "inputs": {"type": "object"}, "checks": {"type": "object"}},
                   ["origin_kind", "raw_value", "unit", "display", "formula_id", "run_id", "inputs", "checks", "support"]),
        "claim": ({"text": {"type": "string", "minLength": 1}, "anchor": {"type": "string", "minLength": 1},
                   "evidence_ids": {"type": "array", "items": {"type": "string"}},
                   "result_ids": {"type": "array", "items": {"type": "string"}},
                   "core": {"type": "boolean"}, "quantitative": {"type": "boolean"},
                   "conditions": {"type": "string"}, "citations": {"type": "array"}},
                  ["origin_kind", "text", "anchor", "evidence_ids", "result_ids", "core", "quantitative", "conditions", "support"]),
        "asset": ({"asset_type": enum(["data_plot", "engineering_drawing", "schematic", "quoted_figure", "table"]),
                   "status": enum(["planned", "missing", "generated", "final"]),
                   "output_path": {"type": ["string", "null"]}, "purpose": {"type": "string"},
                   "ai_image_allowed": {"type": "boolean"}},
                  ["origin_kind", "asset_type", "status", "purpose", "ai_image_allowed"]),
        "gap": ({"description": {"type": "string"}, "affected_ids": {"type": "array"},
                 "status": enum(["open", "resolved", "waived"]), "resolution": {"type": ["string", "null"]}},
                ["description", "affected_ids", "status"]),
        "revision": ({"comment": {"type": "string"}, "anchor": {"type": "string"},
                      "status": enum(["open", "addressed", "conflict", "confirmed"]),
                      "response": {"type": ["string", "null"]}}, ["comment", "anchor", "status"]),
        "review": ({"target_id": {"type": "string"}, "target_signature": {"type": "string"},
                    "dimension": enum(["identity", "support", "model", "page", "originality", "writing", "standard"]),
                    "verdict": enum(["pass", "fail", "partial", "conditional"]),
                    "reviewer": {"type": "string", "minLength": 1}, "method": {"type": "string", "minLength": 1},
                    "note": {"type": "string", "minLength": 1}, "evidence": {"type": "array", "minItems": 1,
                    "items": {"type": "object", "required": ["locator", "observation"], "properties": {
                        "locator": {"type": "string", "minLength": 1}, "observation": {"type": "string", "minLength": 1}}}}},
                   ["target_id", "target_signature", "dimension", "verdict", "reviewer", "method", "note", "evidence"]),
    }
    extra, fields = specific[kind]
    properties.update(extra)
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "title": f"Thesis {kind}",
            "type": "object", "required": required + fields, "properties": properties,
            "additionalProperties": True}

PROJECT_SCHEMA = {"type": "object", "required": ["schema_version", "project_id", "title", "degree", "thesis_type", "paths"],
                  "properties": {"schema_version": {"const": VERSION}, "project_id": {"type": "string", "minLength": 1},
                                 "title": {"type": "string", "minLength": 1},
                                 "degree": enum(["bachelor", "master", "doctor"]),
                                 "thesis_type": enum(["engineering-design", "experimental", "simulation", "software"]),
                                 "source_of_truth": enum(["manuscript", "word"]), "paths": {"type": "object"}}}

SCHOOL_SCHEMA = {"type": "object", "required": ["schema_version", "profile_id", "status", "requirements", "conflicts"],
                "properties": {"schema_version": {"const": VERSION}, "profile_id": {"type": "string", "minLength": 1},
                               "status": enum(["unconfirmed", "confirmed"]), "requirements": {"type": "object"},
                               "conflicts": {"type": "array"}, "template": {"type": ["string", "null"]},
                               "reference_doc": {"type": ["string", "null"]}, "citation_style": {"type": ["string", "null"]},
                               "format": {"type": "object", "not": {"required": ["line_spacing", "line_spacing_pt"]}, "properties": {
                                   "cjk_font": {"type": "string"}, "latin_font": {"type": "string"},
                                   "numbering": enum(["chapter", "continuous"]), "number_separator": enum(["-", "."]),
                                   "equation_layout": enum(["right", "caption"]),
                                   "header_text": {"type": "string"}, "chapter_new_page": {"type": "boolean"},
                                   "first_line_chars": {"type": "number", "minimum": 0, "maximum": 8},
                                   "body_size_pt": {"type": "number", "minimum": 5, "maximum": 72},
                                   "heading_size_pt": {"type": "number", "minimum": 5, "maximum": 72},
                                   "line_spacing": {"type": "number", "exclusiveMinimum": 0, "maximum": 5},
                                   "line_spacing_pt": {"type": "number", "minimum": 5, "maximum": 100},
                                   "margins_mm": {"type": "object", "additionalProperties": {"type": "number", "minimum": 0, "maximum": 80}}}}}}
