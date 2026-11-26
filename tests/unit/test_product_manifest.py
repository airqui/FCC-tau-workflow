from copy import deepcopy
from pathlib import Path

import pytest
import yaml

from fcc_tau_workflow.manifest_contract_v2 import LEGACY_RELATIONS
from fcc_tau_workflow.product_manifest import (
    authoritative_event_key,
    load_campaign_config,
    load_input_manifest,
    load_product_manifest,
)


REPO = Path(__file__).resolve().parents[2]
CANONICAL = REPO / "configs/examples/workflow_product_manifest_v2.example.yaml"
HISTORICAL = REPO / "configs/examples/workflow_product_manifest_v1.example.yaml"


def canonical():
    return yaml.safe_load(CANONICAL.read_text())


def write(tmp_path, data):
    path = tmp_path / "products.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    return path


def test_valid_canonical_reco_mc_truth_link_manifest():
    data = load_product_manifest(CANONICAL)
    assert data["truth_relations"]["primary_collection"] == "RecoMCTruthLink"
    assert data["association_contract"] == "fcc_tau_association_v2"


def test_valid_multifile_inventory_and_colliding_event_numbers(tmp_path):
    data = canonical()
    second = deepcopy(data["products"][0])
    second["source_file_id"] = "910000001"
    second["input_artifact"]["uri"] = "/data/input/out_1.hepmc"
    data["products"].append(second)
    loaded = load_product_manifest(write(tmp_path, data))
    assert len(loaded["products"]) == 2
    assert authoritative_event_key("P8H", "910000000", 0) != authoritative_event_key("P8H", "910000001", 0)


def test_missing_required_scientific_metadata(tmp_path):
    data = canonical()
    del data["products"][0]["truth_definition_version"]
    with pytest.raises(ValueError, match="truth_definition_version"):
        load_product_manifest(write(tmp_path, data))


def test_duplicate_source_id_is_rejected(tmp_path):
    data = canonical()
    data["products"].append(deepcopy(data["products"][0]))
    with pytest.raises(ValueError, match="duplicate source_file_id"):
        load_product_manifest(write(tmp_path, data))


def test_mismatched_sample_identity_is_rejected(tmp_path):
    data = canonical()
    data["products"][0]["sample"] = "W"
    with pytest.raises(ValueError, match="sample"):
        load_product_manifest(write(tmp_path, data))


def test_incorrect_event_count_metadata_is_rejected(tmp_path):
    data = canonical()
    data["products"][0]["direct_assignment"]["event_count"] = 999
    with pytest.raises(ValueError, match="event_count"):
        load_product_manifest(write(tmp_path, data))


def test_missing_or_incorrect_relation_declaration_is_rejected(tmp_path):
    data = canonical()
    data["truth_relations"]["collections"] = [
        item for item in data["truth_relations"]["collections"]
        if item["name"] != "RecoMCTruthLink"
    ]
    with pytest.raises(ValueError, match="missing required truth relation"):
        load_product_manifest(write(tmp_path, data))
    data = canonical()
    data["truth_relations"]["primary_collection"] = "RecoMCTruthLinkTruthlinkV1"
    with pytest.raises(ValueError, match="requires RecoMCTruthLink"):
        load_product_manifest(write(tmp_path, data))


def test_invalid_assignment_version_is_rejected(tmp_path):
    data = canonical()
    data["products"][0]["direct_assignment"]["definition_version"] = "truthlink_assignment_v2"
    with pytest.raises(ValueError, match="definition_version"):
        load_product_manifest(write(tmp_path, data))


def test_missing_checksum_or_receipt_is_rejected(tmp_path):
    data = canonical()
    del data["products"][0]["rec"]["checksum"]
    with pytest.raises(ValueError, match="checksum or provenance_receipt"):
        load_product_manifest(write(tmp_path, data))


def test_explicit_historical_truthlink_v1_compatibility(tmp_path):
    assert load_product_manifest(HISTORICAL)["schema_version"].endswith("_v1")
    data = canonical()
    data["manifest_purpose"] = "historical_compatibility"
    relations = data["truth_relations"]
    relations["profile"] = "legacy_truthlink_v1"
    relations["primary_collection"] = "RecoMCTruthLinkTruthlinkV1"
    relations["generation_mode"] = "historical_unknown"
    relations["compatibility_mode"] = "historical_read_only"
    relations["collections"] = [dict(item) for item in LEGACY_RELATIONS]
    inventory = data["products"][0]["rec"]["collection_inventory"]
    inventory[:] = [item for item in inventory if item["name"] not in {
        "RecoMCTruthLink", "MCTruthRecoLink", "MarlinTrkTracksMCTruthLink",
        "MCTruthMarlinTrkTracksLink", "ClusterMCTruthLink",
        "MCTruthClusterLink", "CalohitMCTruthLink",
    }]
    inventory.extend(
        {"name": item["name"], "collection_type": "relation", "total_entries": 0}
        for item in LEGACY_RELATIONS if item["required"]
    )
    assert load_product_manifest(write(tmp_path, data))["truth_relations"]["profile"] == "legacy_truthlink_v1"


def test_implicit_legacy_fallback_is_rejected(tmp_path):
    data = canonical()
    data["truth_relations"]["primary_collection"] = "RecoMCTruthLinkTruthlinkV1"
    with pytest.raises(ValueError, match="requires RecoMCTruthLink"):
        load_product_manifest(write(tmp_path, data))


def test_input_and_campaign_manifests_and_duplicate_source_rejection(tmp_path):
    input_path = REPO / "configs/examples/workflow_input_manifest_v1.example.yaml"
    campaign_path = REPO / "configs/examples/workflow_campaign_config_v1.example.yaml"
    assert len(load_input_manifest(input_path)["sources"]) == 2
    assert load_campaign_config(campaign_path)["reconstruction"]["truth_relation_profile"] == "standard_reco_mc_truth_link_v1"
    data = yaml.safe_load(input_path.read_text())
    data["sources"][1]["source_file_id"] = data["sources"][0]["source_file_id"]
    path = tmp_path / "inputs.yaml"
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError, match="duplicate source_file_id"):
        load_input_manifest(path)


def test_intermediate_manifest_is_explicit_and_may_be_incomplete(tmp_path):
    data = canonical()
    data["manifest_status"] = "intermediate"
    data["products"][0] = {"source_file_id": "910000000", "sample": "P8H"}
    assert load_product_manifest(write(tmp_path, data))["manifest_status"] == "intermediate"


def test_final_manifest_requires_collection_inventory_relation_presence(tmp_path):
    data = canonical()
    data["products"][0]["rec"]["collection_inventory"] = []
    with pytest.raises(ValueError, match="endpoint collections"):
        load_product_manifest(write(tmp_path, data))
