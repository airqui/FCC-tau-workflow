#!/usr/bin/env python3
"""Preflight or explicitly run one micro-SIM/REC source from a pinned campaign."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
from fcc_tau_workflow.manifest_contract_v2 import validate_campaign_config, validate_input_manifest


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_hash(path: Path, expected: str) -> None:
    actual = digest(path)
    if actual != expected:
        raise ValueError(f"{path}: expected SHA-256 {expected}, found {actual}")


def check_revisions(manifest: Path, revisions: dict) -> Path:
    packages = {}
    for line in manifest.read_text().splitlines():
        fields = line.split(";")
        if len(fields) >= 4:
            packages[fields[0].strip()] = Path(fields[3].strip())
    for package, expected in revisions.items():
        if package not in packages:
            raise ValueError(f"missing package in LCG externals manifest: {package}")
        metadata = (packages[package] / f".buildinfo_{package}.txt").read_text()
        match = re.search(r"\bREVISION:\s*([0-9a-f]{7,40})\b", metadata)
        if not match or not expected.startswith(match[1]):
            raise ValueError(f"{package}: installed revision {match[1] if match else 'unknown'} != {expected}")
    return packages["k4geo"] / "share/k4geo"


def pinned_environment(profile: dict, config: Path) -> dict:
    software, detector = profile["software"], profile["detector"]
    manifests = Path(software["lcg_externals_manifest"])
    setup = Path(software["key4hep_setup"])
    check_hash(setup, software["setup_sha256"])
    check_hash(manifests, software["lcg_externals_sha256"])
    geometry_root = check_revisions(manifests, software["package_revisions"])
    model = detector["model"]
    compact_template = f"$K4GEO/FCCee/ILD_FCCee/compact/{model}/{model}.xml"
    if model != "ILD_FCCee_v01" or detector["compact_file"] != compact_template:
        raise ValueError("campaign requires the standard ILD_FCCee_v01 compact path")
    compact = geometry_root / compact_template.removeprefix("$K4GEO/")
    check_hash(compact, detector["compact_sha256"])

    checkout = (config.parent / software["ildconfig_checkout"]).resolve()
    expected = software["ildconfig_commit"]
    head = subprocess.check_output(["git", "-C", checkout, "rev-parse", "HEAD"], text=True).strip()
    if head != expected:
        raise ValueError(f"ILDConfig at {checkout}: expected {expected}, found {head}")
    if subprocess.check_output(["git", "-C", checkout, "status", "--porcelain"], text=True):
        raise ValueError(f"pinned ILDConfig checkout is dirty: {checkout}")
    steering = checkout / profile["reconstruction"]["configuration"]
    if steering != checkout / "StandardConfig/production/ILDReconstruction.py" or not steering.is_file():
        raise ValueError(f"missing standard ILD reconstruction steering: {steering}")
    env = dict(os.environ, FCC_TAU_REPO=str(REPO), FCC_TAU_CAMPAIGN=profile["campaign_id"],
               KEY4HEP_SETUP=str(setup), ILDCONFIG_ROOT=str(checkout), ILDCONFIG_DIR=str(steering.parent),
               FCC_TAU_ILDCONFIG_COMMIT=expected, FCC_TAU_DETECTOR_MODEL=model,
               FCC_TAU_GEOMETRY_SHA256=detector["compact_sha256"], COMPACT_FILE=str(compact),
               FCC_TAU_ISOLATE_STEERING="1",
               FCC_TAU_CMS_ENERGY=str(profile["reconstruction"]["cms_energy_gev"]))
    env.pop("FCC_TAU_ENV_LOADED_REPO", None)
    return env


def select_source(profile: dict, manifest: Path, source_id: str, events: int) -> tuple[dict, Path]:
    data = validate_input_manifest(yaml.safe_load(manifest.read_text()))
    for field in ("campaign_id", "sample"):
        if data[field] != profile[field]:
            raise ValueError(f"input manifest {field} does not match campaign")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", source_id):
        raise ValueError("invalid source_file_id for an output directory")
    source = next((entry for entry in data["sources"] if entry["source_file_id"] == source_id), None)
    if source is None:
        raise ValueError(f"source_file_id not present in input manifest: {source_id}")
    path = (manifest.parent / source["uri"]).resolve()
    if source["format"] != "stdhep" or not path.name.endswith((".stdhep", ".stdhep.gz")):
        raise ValueError("smoke input must be generator STDHEP for a fresh micro-SIM")
    if source.get("event_count") is not None and events > source["event_count"]:
        raise ValueError("requested smoke scope exceeds the source event count")
    if source.get("checksum", {}).get("algorithm") != "sha256":
        raise ValueError("smoke input requires a SHA-256 checksum")
    check_hash(path, source["checksum"]["value"])
    return source, path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--run", action="store_true", help="execute SIM, REC and relation validation")
    parser.add_argument("--source-id")
    parser.add_argument("--events", type=int, choices=(1, 2, 3), default=3)
    args = parser.parse_args()
    try:
        config = args.config.resolve()
        profile = validate_campaign_config(yaml.safe_load(config.read_text()))
        env = pinned_environment(profile, config)
        activate = 'source "$1" && shift && test "$(realpath "$K4GEO/${COMPACT_FILE#*/share/k4geo/}")" = "$(realpath "$COMPACT_FILE")" && '
        shell = ["bash", "-c", activate + 'command -v ddsim k4run', "preflight", str(REPO / "scripts/workflow/env.sh")]
        subprocess.run(shell, env=env, check=True)
        if not args.run:
            print("PASS: pinned campaign configuration and dependencies")
            return
        if not args.source_id:
            raise ValueError("--run requires --source-id")
        manifest_value = os.path.expandvars(profile["input_manifest"])
        if "$" in manifest_value:
            raise ValueError("set FCC_TAU_INPUT_MANIFEST to the canonical generator input manifest")
        manifest = (config.parent / manifest_value).resolve()
        manifest_hash = digest(manifest)
        source, path = select_source(profile, manifest, args.source_id, args.events)
        root_value = os.path.expandvars(profile["outputs"]["root"])
        if "$" in root_value:
            raise ValueError("set FCC_TAU_PRODUCTION to an output root")
        root = Path(root_value).resolve()
        out = root / profile["outputs"]["source_directory"].format(source_file_id=args.source_id)
        out.mkdir(parents=True)
        env.update(FCC_TAU_PRODUCTION=str(out), FCC_TAU_OUTPUT=str(out / "outputs"),
                   FCC_TAU_TMP=str(out / "tmp"), FCC_TAU_LOG=str(out / "logs"))
        chain = REPO / "scripts/workflow/run_chain.sh"
        stem = path.name.removesuffix(".gz").removesuffix(".stdhep")
        base = out / "outputs" / stem / stem
        check = REPO / "scripts/validation/validate_canonical_rec.py"
        context = dict(campaign_id=profile["campaign_id"], sample=profile["sample"],
                       source_file_id=args.source_id, input_manifest=str(manifest),
                       input_manifest_sha256=manifest_hash, input_file=str(path),
                       input=source, software=profile["software"], detector=profile["detector"],
                       reconstruction=profile["reconstruction"])
        subprocess.run([chain, path, str(args.events)], env=env, check=True)
        check_hash(manifest, manifest_hash)
        check_hash(path, source["checksum"]["value"])
        subprocess.run(["bash", "-c", activate + 'exec python -B "$@"', "validate",
                        str(REPO / "scripts/workflow/env.sh"), str(check), f"{base}_SIM.edm4hep.root",
                        f"{base}_REC.edm4hep.root", str(args.events), str(out / profile["outputs"]["validation_receipt"])],
                       input=json.dumps(context), text=True, env=env, check=True)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"campaign error: {error}\n")


if __name__ == "__main__":
    main()
