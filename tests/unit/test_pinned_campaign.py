from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from scripts.validation.validate_canonical_rec import aligned_events, inspect_relations
from scripts.workflow.run_pinned_campaign import check_revisions, digest, select_source
from fcc_tau_workflow.manifest_contract_v2 import CANONICAL_RELATIONS, validate_campaign_config


REPO = Path(__file__).resolve().parents[2]


def test_campaign_uses_canonical_schema_and_stdhep_manifest(tmp_path):
    profile = validate_campaign_config(yaml.safe_load(
        (REPO / "configs/campaigns/ild_pr209_smoke.yaml").read_text()))
    source = tmp_path / "generator.stdhep"
    source.write_bytes(b"synthetic")
    manifest = tmp_path / "inputs.yaml"
    data = dict(schema_version="fcc_tau_input_manifest_v1", campaign_id=profile["campaign_id"],
                sample=profile["sample"], sources=[dict(
                    source_file_id="000123", uri=source.name, format="stdhep", metadata={},
                    event_count=2, checksum=dict(algorithm="sha256", value=digest(source)))])
    manifest.write_text(yaml.safe_dump(data))
    assert select_source(profile, manifest, "000123", 2)[1] == source
    with pytest.raises(ValueError, match="exceeds"):
        select_source(profile, manifest, "000123", 3)
    data["sources"][0]["format"] = "edm4hep_root"
    manifest.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError, match="fresh micro-SIM"):
        select_source(profile, manifest, "000123", 2)


def test_package_revision_mismatch_fails(tmp_path):
    manifest = tmp_path / "externals.txt"
    manifest.write_text(f"k4geo; 7652d; HEAD; {tmp_path};\n")
    (tmp_path / ".buildinfo_k4geo.txt").write_text("HASH: 7652d, REVISION: 8332d82, PLATFORM: el9")
    assert check_revisions(manifest, {"k4geo": "8332d82" + "0" * 33}) == tmp_path / "share/k4geo"
    with pytest.raises(ValueError, match="installed revision 8332d82"):
        check_revisions(manifest, {"k4geo": "0" * 40})


class Collection(list):
    def getTypeName(self):
        return "edm4hep::CalorimeterHitCollection" if self.calo else "other"


def endpoint(collection_id, index):
    oid = SimpleNamespace(collectionID=collection_id, index=index)
    return SimpleNamespace(getObjectID=lambda: oid)


def event():
    collections = {}
    for spec in CANONICAL_RELATIONS:
        for key in ("from_collection", "to_collection"):
            name = spec[key]
            if name not in collections:
                collection = Collection([endpoint(len(collections), 0)])
                collection.calo = name == "CalorimeterHits"
                collections[name] = collection
    for spec in CANONICAL_RELATIONS:
        start, end = (collections[spec[key]][0] for key in ("from_collection", "to_collection"))
        if "inverse_of" in spec:
            start, end = end, start
        weight = 2. if "inverse_of" in spec else 1.
        link = SimpleNamespace(getFrom=lambda obj=start: obj, getTo=lambda obj=end: obj,
                               getWeight=lambda value=weight: value)
        collections[spec["name"]] = Collection([link])
        collections[spec["name"]].calo = False
    return collections, SimpleNamespace(get=collections.__getitem__, getAvailableCollections=collections.keys)


def test_relation_payload_keeps_ordinal_identity_and_flags_empty():
    collections, first = event()
    collections["CalohitMCTruthLink"].clear()
    _, second = event()
    rows = inspect_relations([first, second], 2, "W", "000123")
    assert [(row["sample"], row["source_file_id"], row["event_in_file"]) for row in rows] == [
        ("W", "000123", 0), ("W", "000123", 1)]
    assert rows[0]["present_but_empty"] == ["CalohitMCTruthLink"]
    assert rows[1]["relations"]["CalohitMCTruthLink"] == 1


@pytest.mark.parametrize("inverse_name", [spec["name"] for spec in CANONICAL_RELATIONS
                                           if "inverse_of" in spec])
def test_persisted_inverse_orientation_is_required(inverse_name):
    collections, frame = event()
    assert inspect_relations([frame], 1, "W", "000123")[0]["relations"][inverse_name] == 1
    link = collections[inverse_name][0]
    link.getFrom, link.getTo = link.getTo, link.getFrom
    with pytest.raises(ValueError, match=f"invalid endpoint in {inverse_name}"):
        inspect_relations([frame], 1, "W", "000123")


@pytest.mark.parametrize("failure", ["non-finite weight", "invalid endpoint", "missing relation", "inverse endpoints"])
def test_relation_payload_rejects_invalid_content(failure):
    collections, frame = event()
    link = collections["RecoMCTruthLink"][0]
    if failure == "non-finite weight":
        link.getWeight = lambda: float("nan")
    elif failure == "invalid endpoint":
        pfo_collection_id = link.getFrom().getObjectID().collectionID
        link.getFrom = lambda: endpoint(pfo_collection_id, 99)
    elif failure == "missing relation":
        del collections["RecoMCTruthLink"]
    else:
        inverse = collections["MCTruthRecoLink"][0]
        other_mc = endpoint(inverse.getTo().getObjectID().collectionID, 1)
        collections["MCParticles"].append(other_mc)
        inverse.getTo = lambda: other_mc
    with pytest.raises(ValueError, match=failure):
        inspect_relations([frame], 1, "W", "000123")


def test_sim_rec_alignment_rejects_scope_and_header_changes():
    def frame(number):
        return {"EventHeader": [SimpleNamespace(getRunNumber=lambda: 1, getEventNumber=lambda: number)]}
    with pytest.raises(ValueError, match="event counts differ"):
        list(aligned_events([frame(1)], []))
    with pytest.raises(ValueError, match="header mismatch"):
        list(aligned_events([frame(1)], [frame(2)]))
