#!/usr/bin/env python3
"""Preflight or explicitly run one SIM/REC source from a pinned campaign."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
from fcc_tau_workflow.product_manifest import load_campaign_config, load_input_manifest

INPUT_SUFFIXES = {"stdhep": (".stdhep", ".stdhep.gz"), "hepmc3": (".hepmc", ".hepmc3")}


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
    manifests = (config.parent / software["lcg_externals_manifest"]).absolute()
    setup = (config.parent / software["key4hep_setup"]).absolute()
    check_hash(setup, software["setup_sha256"])
    check_hash(manifests, software["lcg_externals_sha256"])
    geometry_root = check_revisions(manifests, software["package_revisions"])
    model = detector["model"]
    configured_compact = detector["compact_file"]
    if configured_compact.startswith("$K4GEO/"):
        compact = geometry_root / configured_compact.removeprefix("$K4GEO/")
    else:
        compact = config.parent / configured_compact
    compact = compact.resolve()
    if compact.suffix != ".xml" or compact.stem != model:
        raise ValueError(f"detector model {model!r} must match the compact XML basename: {compact}")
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
               FCC_TAU_ISOLATE_STEERING="1", FCC_TAU_RECO_EXPLICIT_COMPACT="1",
               FCC_TAU_K4GEO_ROOT=str(geometry_root.resolve()),
               FCC_TAU_CMS_ENERGY=str(profile["reconstruction"]["cms_energy_gev"]))
    env.pop("FCC_TAU_ENV_LOADED_REPO", None)
    return env


def event_limit(profile: dict, override: int | None) -> int:
    simulation = profile.get("simulation", {})
    if not isinstance(simulation, dict):
        raise ValueError("simulation must be a mapping")
    if "input_format" in simulation:
        input_format = simulation["input_format"]
        if not isinstance(input_format, str) or input_format not in INPUT_SUFFIXES:
            raise ValueError(f"unsupported simulation.input_format: {input_format!r}")
    default = simulation.get("events_per_source", 3)
    events = default if override is None else override
    if any(type(value) is not int or value < 1 for value in (default, events)):
        raise ValueError("event limit must be a positive integer")
    return events


def select_source(profile: dict, manifest: Path, source_id: str, events: int) -> tuple[dict, Path]:
    events = event_limit(profile, events)
    data = load_input_manifest(manifest)
    for field in ("campaign_id", "sample"):
        if data[field] != profile[field]:
            raise ValueError(f"input manifest {field} does not match campaign")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", source_id):
        raise ValueError("invalid source_file_id for an output directory")
    source = next((entry for entry in data["sources"] if entry["source_file_id"] == source_id), None)
    if source is None:
        raise ValueError(f"source_file_id not present in input manifest: {source_id}")
    path = (manifest.parent / source["uri"]).resolve()
    input_format = source["format"]
    if input_format not in INPUT_SUFFIXES:
        raise ValueError(f"unsupported input manifest format for a fresh micro-SIM: {input_format!r}")
    configured_format = profile.get("simulation", {}).get("input_format", input_format)
    if configured_format != input_format:
        raise ValueError(f"campaign input format {configured_format!r} disagrees with source format {input_format!r}")
    if not path.name.endswith(INPUT_SUFFIXES[input_format]):
        raise ValueError(f"generator {input_format.upper()} input has an incompatible filename: {path}")
    if source.get("event_count") is not None and events > source["event_count"]:
        raise ValueError("requested event limit exceeds the source event count")
    if source.get("checksum", {}).get("algorithm") != "sha256":
        raise ValueError("generator input requires a SHA-256 checksum")
    check_hash(path, source["checksum"]["value"])
    return source, path


def output_directory(profile: dict, source_id: str) -> Path:
    root_value = os.path.expandvars(profile["outputs"]["root"])
    if "$" in root_value:
        raise ValueError("set FCC_TAU_PRODUCTION to an output root")
    template = profile["outputs"]["source_directory"]
    name = template.replace("{source_file_id}", source_id)
    if "{source_file_id}" not in template or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name):
        raise ValueError("outputs.source_directory must name a distinct directory containing {source_file_id}")
    return Path(root_value).resolve() / name


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--run", action="store_true", help="execute SIM, REC and relation validation")
    parser.add_argument("--source-id")
    parser.add_argument("--events", type=int, help="override simulation.events_per_source (default: 3)")
    args = parser.parse_args()
    try:
        config = args.config.resolve()
        profile = load_campaign_config(config)
        events = event_limit(profile, args.events)
        if args.run and not args.source_id:
            raise ValueError("--run requires --source-id")
        env = pinned_environment(profile, config)
        activate = (
            'source "$1" && shift && '
            'if [[ -z "${K4GEO:-}" || "$(realpath "$K4GEO")" != "$FCC_TAU_K4GEO_ROOT" ]]; then '
            'echo "Activated K4GEO does not match the pinned k4geo package" >&2; exit 1; fi; '
        )
        shell = ["bash", "-c", activate + 'command -v ddsim k4run', "preflight", str(REPO / "scripts/workflow/env.sh")]
        subprocess.run(shell, env=env, check=True)
        if args.source_id is not None:
            manifest_value = os.path.expandvars(profile["input_manifest"])
            if "$" in manifest_value:
                raise ValueError("set FCC_TAU_INPUT_MANIFEST to the canonical generator input manifest")
            manifest = (config.parent / manifest_value).resolve()
            manifest_hash = digest(manifest)
            source, path = select_source(profile, manifest, args.source_id, events)
            out = output_directory(profile, args.source_id)
            if out.exists() or out.is_symlink():
                raise FileExistsError(f"refusing to reuse source output directory: {out}")
            print(f"PASS: {args.source_id} | {source['format']} | {events} events | {path} -> {out}", flush=True)
        if not args.run:
            print("PASS: pinned campaign configuration and dependencies")
            return
        out.mkdir(parents=True)
        env.update(FCC_TAU_PRODUCTION=str(out), FCC_TAU_OUTPUT=str(out / "outputs"),
                   FCC_TAU_TMP=str(out / "tmp"), FCC_TAU_LOG=str(out / "logs"),
                   FCC_TAU_INPUT_FORMAT=source["format"])
        chain = REPO / "scripts/workflow/run_chain.sh"
        input_suffix = next(suffix for suffix in INPUT_SUFFIXES[source["format"]] if path.name.endswith(suffix))
        stem = path.name.removesuffix(input_suffix)
        base = out / "outputs" / stem / stem
        check = REPO / "scripts/validation/validate_canonical_rec.py"
        context = dict(campaign_id=profile["campaign_id"], sample=profile["sample"],
                       source_file_id=args.source_id, input_manifest=str(manifest),
                       input_manifest_sha256=manifest_hash, input_file=str(path),
                       input=source, software=profile["software"], detector=profile["detector"],
                       reconstruction=profile["reconstruction"], requested_events=events)
        subprocess.run(["bash", "-c", activate + 'exec "$@"', "run",
                        str(REPO / "scripts/workflow/env.sh"), str(chain), str(path), str(events)],
                       env=env, check=True)
        check_hash(manifest, manifest_hash)
        check_hash(path, source["checksum"]["value"])
        subprocess.run(["bash", "-c", activate + 'exec python -B "$@"', "validate",
                        str(REPO / "scripts/workflow/env.sh"), str(check), f"{base}_SIM.edm4hep.root",
                        f"{base}_REC.edm4hep.root", str(events), str(out / profile["outputs"]["validation_receipt"])],
                       input=json.dumps(context), text=True, env=env, check=True)
    except (KeyError, ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"campaign error: {error}\n")


if __name__ == "__main__":
    main()
