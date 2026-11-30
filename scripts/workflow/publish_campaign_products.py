#!/usr/bin/env python3
"""Publish canonical V2 manifests from successful pinned launcher outputs."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pyarrow.parquet as pq
from podio.root_io import Reader
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "src"), str(REPO)]

from fcc_tau_workflow.product_manifest import load_campaign_config, load_input_manifest, load_product_manifest
from fcc_tau_workflow.manifest_contract_v2 import ANCESTOR_ASSIGNMENT_VERSION, DIRECT_ASSIGNMENT_VERSION, EVENT_KEY_FIELDS
from fcc_tau_workflow.truthlink_assignment import TruthCandidate, assign_truth_to_pfo
from fcc_tau_workflow.truthlink_ancestor_assignment import assign_selected_ancestor
from scripts.workflow.extract_truthlink_assignments import ASSIGNMENT_SCHEMA, CANDIDATE_SCHEMA
from scripts.workflow.extract_lancestor_assignments import ANCESTOR_SCHEMA, is_selected_truth
from scripts.workflow.run_pinned_campaign import output_directory

def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()
def file_record(path, expected=None):
    p = Path(path)
    assert p.resolve(strict=True) == p
    checksum = digest(p)
    if expected is not None:
        assert checksum == expected, p
    return {"uri":str(p),"checksum":{"algorithm":"sha256","value":checksum}}
def artifact(path, kind, events, expected=None, version=None):
    data = dict(file_record(path, expected),format=kind,event_count=events)
    if version is not None:
        data["definition_version"] = version
    return data
def write_json(path, data):
    with path.open("x") as stream:
        json.dump(data,stream,indent=2)
        stream.write("\n")
def write_manifest(path, payload, entries):
    data = {**payload,"products":entries}
    with path.open("x") as stream:
        yaml.safe_dump(data,stream,sort_keys=False)
    assert load_product_manifest(path,check_products=True) == data
def oid(obj):
    value = obj.getObjectID()
    return int(value.collectionID),int(value.index)

def validate_source(source, source_root, stage, profile, gen, input_manifest, input_sha,
                    cwd_commit, truth_version, relations):
    campaign, sample = profile["campaign_id"], profile["sample"]
    receipt = source_root / profile["outputs"].get("validation_receipt", "rec_relations.json")
    r = json.loads(receipt.read_text())
    events_per_source = r["requested_events"]
    assert type(events_per_source) is int and events_per_source > 0
    if gen.get("event_count") is not None:
        assert events_per_source <= gen["event_count"]
    assert (r["status"],r["campaign_id"],r["sample"],r["source_file_id"],r["requested_events"]) == ("PASS",campaign,sample,source,events_per_source)
    assert all(r[k] == profile[k] for k in ("software","detector","reconstruction"))
    assert Path(r["input_manifest"]).resolve() == input_manifest and r["input_manifest_sha256"] == input_sha
    sim, rec = [artifact(r[k]["path"],"edm4hep_root",events_per_source,r[k]["sha256"]) for k in ("sim","rec")]
    assert all(Path(r[k]["path"]).is_relative_to(source_root / "outputs") for k in ("sim", "rec"))
    assert r["input"] == gen
    assert r["no_relation_payload_in_sample"] == [] and len(r["events"]) == events_per_source
    d, a = source_root/"L_direct", source_root/"L_ancestor"
    ds_path, ass_path = d/"extraction_summary.json", a/"summary.json"
    ds, ass = json.loads(ds_path.read_text()),json.loads(ass_path.read_text())
    assert ds["relation_collection"] == "RecoMCTruthLink" and ds["n_events"] == ass["events"] == events_per_source
    assert ds["source_file_id"] == ass["source_file_id"] == source and ass["sample"] == sample
    assert ds["source_file"] == ds["linked_rec_input"] == ass["source_rec"] == rec["uri"]
    assert ds["linked_rec_sha256"] == rec["checksum"]["value"]
    assert ds["assignment_output"] == ass["direct_assignment"] == str(d/"assignments.parquet")
    assert ds["candidate_output"] == str(d/"candidates.parquet")
    assert ass["ancestor_output"] == str(a/"assignments.parquet") and ass["status"] == "PASS"
    assert ds["invalid_mc_or_pfo_references"] == ds["duplicate_pfo_keys"] == ass["invalid_references"] == 0
    direct = artifact(ds["assignment_output"],"parquet",events_per_source,ds["assignment_sha256"],DIRECT_ASSIGNMENT_VERSION)
    candidates = artifact(ds["candidate_output"],"parquet",events_per_source,ds["candidate_sha256"],DIRECT_ASSIGNMENT_VERSION)
    ancestor = artifact(ass["ancestor_output"],"parquet",events_per_source,ass["ancestor_sha256"],ANCESTOR_ASSIGNMENT_VERSION)
    dt, ct, at = [pq.read_table(x["uri"]) for x in (direct,candidates,ancestor)]
    assert dt.schema.equals(ASSIGNMENT_SCHEMA,check_metadata=True)
    assert ct.schema.equals(CANDIDATE_SCHEMA,check_metadata=True)
    assert at.schema.equals(ANCESTOR_SCHEMA.with_metadata({b"version":ANCESTOR_ASSIGNMENT_VERSION.encode()}),check_metadata=True)
    def key(row):
        assert row["source_file_id"] == source
        if "sample" in row:
            assert row["sample"] == sample
        else:
            assert row["source_file"] == rec["uri"]
        return (sample,source,row["event_in_file"],row["pfo_index"])
    drows, arows = ({key(row):row for row in table.to_pylist()} for table in (dt,at))
    crows = defaultdict(list)
    for row in ct.to_pylist():
        crows[key(row)].append(row)
    assert len(drows) == len(arows) == dt.num_rows == at.num_rows == ds["n_pfos"] == ass["pfos"]
    assert ct.num_rows == ds["n_candidate_relations"] == sum(event["relations"]["RecoMCTruthLink"] for event in r["events"]) and drows.keys() == arows.keys()
    inventory, types, events, seen = Counter(),{},[],set()
    reader = Reader(rec["uri"])
    fields = ("raw_weight","track_permille","cluster_permille","track_component","cluster_component")
    for ordinal, (frame, prior) in enumerate(zip(reader.get("events"), r["events"], strict=True)):
        event_key = sample,source,ordinal
        assert tuple(prior[key] for key in EVENT_KEY_FIELDS) == event_key
        for name in frame.getAvailableCollections():
            collection = frame.get(name)
            kind = str(collection.getTypeName())
            assert types.setdefault(name,kind) == kind
            inventory[name] += len(collection)
        assert set(prior["relations"]) == relations
        assert all(len(frame.get(name)) == count for name,count in prior["relations"].items())
        pfos, mc = (list(frame.get(name)) for name in ("PandoraPFOs","MCParticles"))
        assert all(oid(x)[1] == i for i,x in enumerate(mc))
        mc_ids = {oid(x) for x in mc}
        parents = []
        for obj in mc:
            ids = [oid(parent) for parent in obj.getParents()]
            assert all(x in mc_ids for x in ids)
            parents.append([x[1] for x in ids])
        selected = {i for i,obj in enumerate(mc) if is_selected_truth(obj)}
        original = defaultdict(list)
        for link in frame.get("RecoMCTruthLink"):
            start,end = oid(link.getFrom()),oid(link.getTo())
            pfo, idx = start[1],end[1]
            assert 0 <= pfo < len(pfos) and start == oid(pfos[pfo]) and end in mc_ids
            obj = mc[idx]
            original[pfo].append(TruthCandidate.from_packed(mc_index=idx,pdg=obj.getPDG(),charge=obj.getCharge(),
                               generator_status=obj.getGeneratorStatus(),created_in_simulation=obj.isCreatedInSimulation(),
                               raw_weight=link.getWeight()))
        dr, ar = Counter(),Counter()
        for i,pfo in enumerate(pfos):
            assert oid(pfo)[1] == i
            k = (*event_key,i)
            seen.add(k)
            direct_row, ancestor_row = drows[k],arows[k]
            candidate_rows = crows.get(k,[])
            assert Counter((x["candidate_mc_index"],*(x[f] for f in fields)) for x in candidate_rows) == Counter(
                (x.mc_index,*(getattr(x,f) for f in fields)) for x in original[i])
            expected = assign_truth_to_pfo(original[i])
            chosen = expected.candidate
            idx = direct_row["assigned_mc_index"]
            assert idx == (chosen.mc_index if chosen is not None else None)
            assert direct_row["truthlink_status"] == expected.status == ancestor_row["direct_status"]
            assert (idx,direct_row["assigned_mc_pdg"]) == (ancestor_row["direct_mc_index"],ancestor_row["direct_mc_pdg"])
            if idx is not None:
                assert 0 <= idx < len(mc) and direct_row["assigned_mc_pdg"] == mc[idx].getPDG()
            assert all(direct_row[f] == ancestor_row[f] == (getattr(chosen,f) if chosen is not None else None) for f in fields)
            expected_ancestor = assign_selected_ancestor(expected.status,idx,parents,selected)
            anc = ancestor_row["ancestor_mc_index"]
            assert (ancestor_row["ancestor_status"],anc,ancestor_row["ancestor_depth"]) == (
                expected_ancestor.status,expected_ancestor.assigned_mc_index,expected_ancestor.ancestor_depth)
            if anc is not None:
                assert 0 <= anc < len(mc) and ancestor_row["ancestor_mc_pdg"] == mc[anc].getPDG()
            dr[expected.status] += 1
            ar[expected_ancestor.status] += 1
        events.append(dict(zip(EVENT_KEY_FIELDS,event_key)) | dict(pfos=len(pfos),
                      raw_relations=prior["relations"]["RecoMCTruthLink"],direct_status_counts=dict(dr),
                      ancestor_status_counts=dict(ar),
                      ancestors_resolved=sum(ar[x] for x in ("same_direct_selected","promoted_unique_ancestor"))))
    assert len(events) == events_per_source and seen == drows.keys() and crows.keys() <= seen
    for event in events:
        if event["pfos"] == 0:
            assert not event["raw_relations"] and not event["direct_status_counts"] and not event["ancestor_status_counts"]
    direct_status = sum((Counter(e["direct_status_counts"]) for e in events),Counter())
    ancestor_status = sum((Counter(e["ancestor_status_counts"]) for e in events),Counter())
    assert direct_status == ds["status_counts"] and ancestor_status == ass["ancestor_status_counts"]
    rec["collection_inventory"] = [dict(name=name,collection_type=types[name],total_entries=inventory[name]) for name in sorted(types)]
    subdir = stage/source
    joint_path = subdir/"association_validation.json"
    joint = {"status":"PASS","campaign_id":campaign,"sample":sample,"source_file_id":source,
             "events":events,"direct_status_counts":dict(direct_status),"ancestor_status_counts":dict(ancestor_status),
             "rec":rec["checksum"],"direct_assignment":direct,"direct_candidates":candidates,"ancestor_assignment":ancestor,
             "extractor_commit":cwd_commit,"rec_receipt":file_record(receipt),
             "direct_extraction_summary":file_record(ds_path),"ancestor_extraction_summary":file_record(ass_path)}
    entry = dict(source_file_id=source,sample=sample,event_count=events_per_source,input_artifact=gen,sim=sim,rec=rec,
                 direct_assignment=direct,direct_candidates=candidates,ancestor_assignment=ancestor,
                 truth_definition_version=truth_version,validation=dict(status="passed",receipt=str(joint_path),
                     receipts={name:file_record(path) for name,path in
                     (("rec_relations",receipt),("direct_extraction",ds_path),("ancestor_extraction",ass_path))}))
    return entry, joint

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("--production-root", type=Path, required=True)
    parser.add_argument("--source-id", action="append", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with Python assertions enabled")
    config = args.profile.resolve(strict=True)
    root = args.production_root.resolve(strict=True)
    stage = args.output_dir.resolve()
    if args.output_dir.exists() or args.output_dir.is_symlink():
        parser.error(f"output already exists: {args.output_dir}")
    os.environ["FCC_TAU_PRODUCTION"] = str(root)
    profile = load_campaign_config(config)
    input_manifest = (config.parent / os.path.expandvars(profile["input_manifest"])).resolve(strict=True)
    inputs = load_input_manifest(input_manifest)
    campaign, sample = profile["campaign_id"], profile["sample"]
    if (campaign, sample) != (inputs["campaign_id"], inputs["sample"]):
        parser.error("campaign and input manifest identity mismatch")
    sources = {row["source_file_id"]: row for row in inputs["sources"]}
    if len(set(args.source_id)) != len(args.source_id) or not set(args.source_id) <= sources.keys():
        parser.error("provide distinct source IDs present in the input manifest")
    cwd_commit = subprocess.check_output(["git", "-C", REPO, "rev-parse", "HEAD"], text=True).strip()
    payload = load_product_manifest(REPO / "configs/examples/workflow_product_manifest_v2.example.yaml")
    truth_version = payload["products"][0]["truth_definition_version"]
    relation_spec = payload["truth_relations"]
    if ((relation_spec["profile"], relation_spec["generation_mode"]) !=
            (profile["reconstruction"]["truth_relation_profile"], profile["reconstruction"]["truth_link_generation_mode"])):
        parser.error("publishing requires the integrated standard RecoMCTruthLink profile")
    input_ref = file_record(input_manifest)
    payload.update(campaign_id=campaign, sample=sample, input_manifest=input_ref,
                   campaign_config=file_record(config),
                   **{key: profile[key] for key in ("software", "detector", "reconstruction")})
    entries, joints = [], {}
    for sid in args.source_id:
        source_root = output_directory(profile, sid)
        if source_root.parent != root or source_root.resolve(strict=True) != source_root:
            parser.error(f"source {sid} must be a real directory under {root}")
        try:
            entry, joint = validate_source(
                sid, source_root, stage, profile, sources[sid], input_manifest,
                input_ref["checksum"]["value"], cwd_commit, truth_version,
                {item["name"] for item in relation_spec["collections"]},
            )
        except (AssertionError, KeyError, OSError, ValueError) as error:
            raise SystemExit(f"Source {sid} failed product validation: {error}") from error
        entries.append(entry)
        joints[sid] = joint

    stage.mkdir()
    source_counts, empty, hashes = {}, [], {}
    for entry in entries:
        sid = entry["source_file_id"]
        source_dir = stage / sid
        source_dir.mkdir()
        joint_path = source_dir / "association_validation.json"
        joint = joints[sid]
        write_json(joint_path, joint)
        entry["validation"]["receipts"]["associations"] = file_record(joint_path)
        product = source_dir / "products.yaml"
        write_manifest(product, payload, [entry])
        hashes[f"{sid}/products.yaml"] = digest(product)
        events = joint["events"]
        source_counts[sid] = {"events": len(events), "pfos": sum(event["pfos"] for event in events)}
        empty.extend([event[field] for field in EVENT_KEY_FIELDS] for event in events if not event["pfos"])
    product = stage / "products.yaml"
    write_manifest(product, payload, entries)
    hashes["products.yaml"] = digest(product)
    write_json(stage / "interface_validation.json", dict(
        status="PASS", campaign_id=campaign, sample=sample,
        validator="publish_campaign_products",
        event_keys=sum(row["events"] for row in source_counts.values()),
        pfo_keys=sum(row["pfos"] for row in source_counts.values()),
        zero_pfo_event_keys=sorted(empty), sources=source_counts,
        manifest_sha256_by_relative_path=hashes,
    ))
    print(f"PASS: published {len(entries)} canonical V2 sources to {stage}")


if __name__ == "__main__":
    main()
