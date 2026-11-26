"""Public readers for canonical and historical workflow data manifests."""
from __future__ import annotations

import json
from pathlib import Path

import yaml

from .manifest_contract_v2 import (
    ASSOCIATION_CONTRACT,
    CAMPAIGN_CONFIG_SCHEMA,
    INPUT_MANIFEST_SCHEMA,
    PRODUCT_MANIFEST_SCHEMA,
    validate_campaign_config,
    validate_input_manifest,
    validate_product_manifest_v2,
)

SCHEMA_VERSION = PRODUCT_MANIFEST_SCHEMA
LEGACY_SCHEMA_VERSION = "fcc_tau_workflow_product_manifest_v1"
LEGACY_ASSOCIATION_CONTRACT = "fcc_tau_association_v1"
DIRECT_COLUMNS = {"source_file_id", "event_in_file", "pfo_index", "truthlink_status", "assigned_mc_index"}
ANCESTOR_COLUMNS = {"sample", "source_file_id", "event_in_file", "pfo_index", "ancestor_status", "ancestor_mc_index"}


def load_product_manifest(path: str | Path, *, check_products: bool = False) -> dict:
    source = Path(path)
    data = json.loads(source.read_text()) if source.suffix.lower() == ".json" else yaml.safe_load(source.read_text())
    if not isinstance(data, dict):
        raise ValueError("workflow product manifest must contain a mapping")
    if data.get("schema_version") == SCHEMA_VERSION:
        validate_product_manifest_v2(data)
        if check_products:
            _validate_product_files_v2(data)
        return data
    if data.get("schema_version") != LEGACY_SCHEMA_VERSION:
        raise ValueError("unsupported workflow product manifest schema")
    if data.get("association_contract") != LEGACY_ASSOCIATION_CONTRACT:
        raise ValueError("unsupported historical association contract")
    if not isinstance(data.get("sample"), str) or not data["sample"]:
        raise ValueError("product manifest requires sample")
    products = data.get("products")
    if not isinstance(products, list) or not products:
        raise ValueError("product manifest requires products")
    required = {"source_file_id", "source_rec", "direct_assignment", "ancestor_assignment", "truth_definition_version", "input_provenance"}
    seen = set()
    for entry in products:
        if not isinstance(entry, dict) or required - set(entry):
            raise ValueError("incomplete product entry")
        source_id = str(entry["source_file_id"])
        if source_id in seen:
            raise ValueError(f"duplicate source_file_id: {source_id}")
        seen.add(source_id)
        if check_products:
            _validate_product_files(entry)
    return data


def authoritative_event_key(sample: str, source_file_id: str, event_in_file: int) -> tuple[str, str, int]:
    """Return the order-independent cross-repository event identity."""
    if not sample or not str(source_file_id) or int(event_in_file) < 0:
        raise ValueError("invalid event identity")
    return str(sample), str(source_file_id), int(event_in_file)


def load_input_manifest(path: str | Path) -> dict:
    source = Path(path)
    data = json.loads(source.read_text()) if source.suffix.lower() == ".json" else yaml.safe_load(source.read_text())
    if not isinstance(data, dict) or data.get("schema_version") != INPUT_MANIFEST_SCHEMA:
        raise ValueError("unsupported input manifest schema")
    return validate_input_manifest(data)


def load_campaign_config(path: str | Path) -> dict:
    source = Path(path)
    data = json.loads(source.read_text()) if source.suffix.lower() == ".json" else yaml.safe_load(source.read_text())
    if not isinstance(data, dict) or data.get("schema_version") != CAMPAIGN_CONFIG_SCHEMA:
        raise ValueError("unsupported campaign configuration schema")
    return validate_campaign_config(data)


def _validate_product_files(entry: dict) -> None:
    import pyarrow.parquet as pq

    for field in ("source_rec", "direct_assignment", "ancestor_assignment", "input_provenance"):
        if not Path(entry[field]).is_file():
            raise FileNotFoundError(entry[field])
    direct = set(pq.ParquetFile(entry["direct_assignment"]).schema_arrow.names)
    ancestor = set(pq.ParquetFile(entry["ancestor_assignment"]).schema_arrow.names)
    if missing := DIRECT_COLUMNS - direct:
        raise ValueError(f"direct product missing columns: {sorted(missing)}")
    if missing := ANCESTOR_COLUMNS - ancestor:
        raise ValueError(f"ancestor product missing columns: {sorted(missing)}")


def _validate_product_files_v2(data: dict) -> None:
    import pyarrow.parquet as pq

    if data["manifest_status"] != "final_validated":
        raise ValueError("physical product checks require final_validated manifest")
    for entry in data["products"]:
        paths = (
            entry["rec"]["uri"], entry["direct_assignment"]["uri"],
            entry["ancestor_assignment"]["uri"], entry["validation"]["receipt"],
        )
        for path in paths:
            if not Path(path).is_file():
                raise FileNotFoundError(path)
        direct = pq.read_table(entry["direct_assignment"]["uri"])
        ancestor = pq.read_table(entry["ancestor_assignment"]["uri"])
        if missing := DIRECT_COLUMNS - set(direct.column_names):
            raise ValueError(f"direct product missing columns: {sorted(missing)}")
        if missing := ANCESTOR_COLUMNS - set(ancestor.column_names):
            raise ValueError(f"ancestor product missing columns: {sorted(missing)}")
        source_id = entry["source_file_id"]
        if set(map(str, direct.column("source_file_id").to_pylist())) != {source_id}:
            raise ValueError("direct source_file_id mismatch")
        if set(map(str, ancestor.column("source_file_id").to_pylist())) != {source_id}:
            raise ValueError("ancestor source_file_id mismatch")
        if set(map(str, ancestor.column("sample").to_pylist())) != {data["sample"]}:
            raise ValueError("ancestor sample mismatch")
