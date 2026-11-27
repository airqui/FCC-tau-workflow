#!/usr/bin/env python3
"""Validate the canonical relation payload of a newly produced micro-REC."""
from __future__ import annotations

from itertools import zip_longest
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from fcc_tau_workflow.manifest_contract_v2 import CANONICAL_RELATIONS, EVENT_KEY_FIELDS
from fcc_tau_workflow.truthlinked_preflight import require_stable_file, require_unchanged


def object_id(obj) -> tuple[int, int]:
    identity = obj.getObjectID()
    return int(identity.collectionID), int(identity.index)


RELATIONS_BY_NAME = {spec["name"]: spec for spec in CANONICAL_RELATIONS}


def inspect_relations(events, expected: int, sample: str, source_id: str) -> list[dict]:
    result = []
    for ordinal, event in enumerate(events):
        identity = (sample, source_id, ordinal)
        available = set(event.getAvailableCollections())
        endpoint_ids = {}
        relations, counts = {}, {}
        for spec in CANONICAL_RELATIONS:
            name = spec["name"]
            if name not in available:
                raise ValueError(f"{identity}: missing relation collection {name}")
            # LCIO-to-EDM4hep stores the three canonical inverse collections
            # in the same typed reco-to-MC order as their forward collections.
            # Use that order for membership and pair comparison. The inverse
            # collection still carries the producer's inverse weights.
            storage = RELATIONS_BY_NAME[spec["inverse_of"]] if "inverse_of" in spec else spec
            from_collection, to_collection = storage["from_collection"], storage["to_collection"]
            for collection in (from_collection, to_collection):
                if collection in endpoint_ids:
                    continue
                if collection == "CalorimeterHits":
                    # ILD uses separate calorimeter hit collections.
                    hits = (event.get(key) for key in available)
                    endpoint_ids[collection] = {
                        object_id(hit) for group in hits
                        if group.getTypeName() == "edm4hep::CalorimeterHitCollection"
                        for hit in group
                    }
                elif collection in available:
                    endpoint_ids[collection] = {object_id(obj) for obj in event.get(collection)}
                else:
                    raise ValueError(f"{identity}: missing endpoint collection {collection}")
            pairs = set()
            links = event.get(name)
            for link in links:
                start, end = object_id(link.getFrom()), object_id(link.getTo())
                if (start not in endpoint_ids[from_collection]
                        or end not in endpoint_ids[to_collection]):
                    raise ValueError(f"{identity}: invalid endpoint in {name}: {(start, end)}")
                if not math.isfinite(link.getWeight()):
                    raise ValueError(f"{identity}: non-finite weight in {name}")
                pairs.add((start, end))
            relations[name] = pairs
            counts[name] = len(links)
        for spec in CANONICAL_RELATIONS:
            inverse = spec.get("inverse_of")
            if inverse and relations[spec["name"]] != relations[inverse]:
                raise ValueError(f"{identity}: inverse endpoints differ for {inverse} and {spec['name']}")
        result.append({**dict(zip(EVENT_KEY_FIELDS, identity)), "relations": counts,
                       "present_but_empty": [name for name, count in counts.items() if count == 0]})
    if len(result) != expected:
        raise ValueError(f"REC has {len(result)} events, expected {expected}")
    return result


def aligned_events(sim, rec):
    missing = object()
    for ordinal, (before, after) in enumerate(zip_longest(sim, rec, fillvalue=missing)):
        if before is missing or after is missing:
            raise ValueError("SIM and REC event counts differ")
        # Check persistent headers as a cross-check of ordering, never as the event key.
        def header(frame):
            return [(h.getRunNumber(), h.getEventNumber()) for h in frame.get("EventHeader")]

        if header(before) != header(after):
            raise ValueError(f"SIM/REC event header mismatch at event_in_file={ordinal}")
        yield after


def main() -> None:
    import hashlib
    import podio.root_io as root_io

    sim, rec, count, receipt = sys.argv[1:]
    paths = [Path(sim), Path(rec)]
    snapshots = [require_stable_file(path, 0) for path in paths]
    context = json.load(sys.stdin)
    readers = [root_io.Reader(str(path)) for path in paths]
    rows = inspect_relations(aligned_events(*(reader.get("events") for reader in readers)),
                             int(count), context["sample"], context["source_file_id"])
    empty = [spec["name"] for spec in CANONICAL_RELATIONS
             if not any(row["relations"][spec["name"]] for row in rows)]
    artifacts = {}
    for name, snapshot in zip(("sim", "rec"), snapshots):
        with snapshot.path.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        require_unchanged(snapshot)
        artifacts[name] = {"path": str(snapshot.path), "sha256": checksum}
    result = {**context, **artifacts, "status": "FAIL" if empty else "PASS",
              "events": rows, "no_relation_payload_in_sample": empty}
    with Path(receipt).open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    if empty:
        raise SystemExit(f"No relation payload observed in {empty}; see {receipt}")
    print(f"PASS: {receipt}")


if __name__ == "__main__":
    main()
