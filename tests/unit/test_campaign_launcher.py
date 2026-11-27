"""Focused tests for campaign selection and stage arguments without event processing."""
from copy import deepcopy
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

from scripts.workflow import run_pinned_campaign as launcher


@pytest.fixture
def pilot(tmp_path):
    config = tmp_path / "pilot.yaml"
    profile = launcher.load_campaign_config(launcher.REPO / "configs/campaigns/ild_pr209_smoke.yaml")
    profile.update(campaign_id="test_pilot", sample="P8_TEST", input_manifest="pilot.inputs.yaml")
    profile["outputs"]["root"] = str(tmp_path / "production")
    profile["simulation"] = {"input_format": "hepmc3", "events_per_source": 15}
    config.write_text(yaml.safe_dump(profile))
    manifest = tmp_path / profile["input_manifest"]
    sources = []
    for name, source_id, events in (("a", "000000007", 19), ("b", "910000001", 30)):
        path = tmp_path / f"{name}.hepmc"
        path.write_bytes(f"synthetic {name}".encode())
        sources.append(dict(source_file_id=source_id, uri=path.name, format="hepmc3", event_count=events,
                            checksum={"algorithm": "sha256", "value": launcher.digest(path)}, metadata={}))
    data = dict(schema_version="fcc_tau_input_manifest_v1", campaign_id=profile["campaign_id"],
                sample=profile["sample"], sources=sources)
    manifest.write_text(yaml.safe_dump(data))
    return config, profile, manifest, data


def test_historical_profile_still_defaults_to_three_events():
    profile = launcher.load_campaign_config(launcher.REPO / "configs/campaigns/ild_pr209_smoke.yaml")
    assert launcher.event_limit(profile, None) == 3
    assert launcher.event_limit(profile, 3) == 3


@pytest.mark.parametrize("limit", [0, -1, True, "15", 15.5])
def test_invalid_limit_rejected(pilot, limit):
    _, profile, _, _ = pilot
    with pytest.raises(ValueError, match="positive integer"):
        launcher.event_limit(profile, limit)
    profile["simulation"]["events_per_source"] = limit
    with pytest.raises(ValueError, match="positive integer"):
        launcher.event_limit(profile, None)


def test_explicit_formats_and_event_limit(pilot):
    _, profile, manifest, data = pilot
    source_id = "000000007"
    assert launcher.event_limit(profile, None) == 15
    assert launcher.event_limit(profile, 18) == 18
    assert launcher.select_source(profile, manifest, source_id, 15)[1].name == "a.hepmc"
    with pytest.raises(ValueError, match="exceeds"):
        launcher.select_source(profile, manifest, source_id, 20)
    data["sources"][0]["format"] = "edm4hep_root"
    manifest.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError, match="unsupported input manifest format"):
        launcher.select_source(profile, manifest, source_id, 15)
    data["sources"][0]["format"] = "stdhep"
    manifest.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError, match="disagrees"):
        launcher.select_source(profile, manifest, source_id, 15)
    with pytest.raises(ValueError, match="incompatible filename"):
        launcher.select_source({**profile, "simulation": {"input_format": "stdhep"}}, manifest, source_id, 15)


def test_two_sources_reordered_and_dispatched_with_separate_outputs(pilot, monkeypatch):
    config, profile, manifest, data = pilot
    original = {s["source_file_id"]: (s, path) for s in data["sources"]
                for _, path in [launcher.select_source(profile, manifest, s["source_file_id"], 15)]}
    data["sources"].reverse()
    manifest.write_text(yaml.safe_dump(data))

    calls = []
    monkeypatch.setattr(launcher, "pinned_environment", lambda *_: {})
    monkeypatch.setattr(launcher.subprocess, "run", lambda argv, **kwargs: calls.append((argv, kwargs)))
    for s in data["sources"]:
        source_id = s["source_file_id"]
        source, path = launcher.select_source(profile, manifest, source_id, 15)
        assert (source, path) == original[source_id]
        monkeypatch.setattr(sys, "argv", ["launcher", str(config), "--source-id", source_id])
        launcher.main()
        assert not launcher.output_directory(profile, source_id).exists()
        monkeypatch.setattr(sys, "argv", [*sys.argv, "--run"])
        launcher.main()

    runs = [call for call in calls if call[0][3] == "run"]
    validations = [call for call in calls if call[0][3] == "validate"]
    assert len(runs) == len(validations) == 2
    for source, (cmd, details), (validation, receipt) in zip(data["sources"], runs, validations, strict=True):
        source_id = source["source_file_id"]
        out = launcher.output_directory(profile, source_id)
        assert out.name == source_id and cmd[-2:] == [str(original[source_id][1]), "15"]
        env = details["env"]
        assert env["FCC_TAU_INPUT_FORMAT"] == "hepmc3"
        assert env["FCC_TAU_OUTPUT"] == str(out / "outputs")
        assert env["FCC_TAU_LOG"] == str(out / "logs")
        assert validation[-2:] == ["15", str(out / "rec_relations.json")]
        assert json.loads(receipt["input"])["source_file_id"] == source_id
        assert json.loads(receipt["input"])["requested_events"] == 15
    with pytest.raises(SystemExit, match="1"):
        launcher.main()


def test_alternative_profile_pins_and_explicit_compact(pilot, tmp_path, monkeypatch):
    config, profile, _, _ = pilot
    setup = tmp_path / "other-setup.sh"
    setup.write_text("# synthetic setup\n")
    package = tmp_path / "other-k4geo"
    package.mkdir()
    metadata = package / ".buildinfo_k4geo.txt"
    metadata.write_text("REVISION: abcdef1")
    externals = tmp_path / "other-externals.txt"
    externals.write_text(f"k4geo; build; HEAD; {package};\n")
    checkout = tmp_path / "other-ILDConfig"
    production = checkout / "StandardConfig/production"
    production.mkdir(parents=True)
    (production / "ILDReconstruction.py").touch()
    compact = package / "share/k4geo/FCCee/TestModel.xml"
    compact.parent.mkdir(parents=True)
    compact.write_text("<geometry/>")
    profile["software"].update(key4hep_setup=setup.name, setup_sha256=launcher.digest(setup),
                               lcg_externals_manifest=externals.name, lcg_externals_sha256=launcher.digest(externals),
                               package_revisions={"k4geo": "abcdef1" + "0" * 33},
                               ildconfig_checkout=checkout.name, ildconfig_commit="1" * 40)
    profile["detector"].update(model="TestModel", compact_file="$K4GEO/FCCee/TestModel.xml",
                               compact_sha256=launcher.digest(compact))
    monkeypatch.setattr(launcher.subprocess, "check_output",
                        lambda args, **_: "1" * 40 if args[-1] == "HEAD" else "")
    env = launcher.pinned_environment(profile, config)
    assert env["KEY4HEP_SETUP"] == str(setup)
    assert env["COMPACT_FILE"] == str(compact) and env["FCC_TAU_RECO_EXPLICIT_COMPACT"] == "1"
    assert env["ILDCONFIG_ROOT"] == str(checkout) and env["FCC_TAU_DETECTOR_MODEL"] == "TestModel"

    for field in ("setup_sha256", "lcg_externals_sha256"):
        broken = deepcopy(profile)
        broken["software"][field] = "0" * 64
        with pytest.raises(ValueError, match="expected SHA-256"):
            launcher.pinned_environment(broken, config)
    broken = deepcopy(profile)
    broken["software"]["ildconfig_commit"] = "0" * 40
    with pytest.raises(ValueError, match="ILDConfig.*expected"):
        launcher.pinned_environment(broken, config)
    compact.write_text("changed geometry")
    with pytest.raises(ValueError, match="expected SHA-256"):
        launcher.pinned_environment(profile, config)
    metadata.write_text("REVISION: deadbee")
    with pytest.raises(ValueError, match="installed revision deadbee"):
        launcher.pinned_environment(profile, config)


@pytest.mark.parametrize(("suffix", "input_format", "limit"), [(".stdhep.gz", None, 3), (".hepmc", "hepmc3", 15)])
def test_chain_stage_arguments_with_stub_commands(tmp_path, suffix, input_format, limit):
    root = tmp_path / "output"
    root.mkdir()
    steering = tmp_path / "steering"
    steering.mkdir()
    for name in ("ddsim_steer.py", "ILDReconstruction.py"):
        (steering / name).touch()
    source = tmp_path / ("events" + suffix)
    if suffix.endswith(".gz"):
        with gzip.open(source, "wb") as stream:
            stream.write(b"synthetic")
    else:
        source.write_bytes(b"synthetic")
    tools = tmp_path / "bin"
    tools.mkdir()
    stub = f"""#!{sys.executable}
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
name = Path(sys.argv[0]).name
Path(os.environ["TEST_ARGS_DIR"], name + ".json").write_text(json.dumps(args))
if name == "ddsim":
    arg = Path(args[args.index("--inputFiles") + 1])
    assert arg.read_bytes() == b"synthetic"
    output = Path(args[args.index("--outputFile") + 1])
else:
    output = Path(next(a.split("=", 1)[1] for a in args if a.startswith("--outputFileBase=")) + "_REC.edm4hep.root")
output.write_bytes(b"synthetic")
"""
    for name in ("ddsim", "k4run"):
        executable = tools / name
        executable.write_text(stub)
        executable.chmod(0o755)
    compact = tmp_path / "TestModel.xml"
    compact.touch()
    env = dict(os.environ, PATH=f"{tools}:{os.environ['PATH']}", FCC_TAU_ENV_LOADED_REPO=str(launcher.REPO),
               FCC_TAU_PRODUCTION=str(root), FCC_TAU_OUTPUT=str(root / "outputs"), FCC_TAU_LOG=str(root / "logs"),
               FCC_TAU_TMP=str(root / "tmp"), FCC_TAU_CAMPAIGN="test", COMPACT_FILE=str(compact),
               ILDCONFIG_DIR=str(steering), FCC_TAU_DETECTOR_MODEL="TestModel", TEST_ARGS_DIR=str(tmp_path),
               FCC_TAU_RECO_EXPLICIT_COMPACT="1" if input_format else "0")
    env.pop("FCC_TAU_INPUT_FORMAT", None)
    if input_format:
        env["FCC_TAU_INPUT_FORMAT"] = input_format
    subprocess.run(["bash", launcher.REPO / "scripts/workflow/run_chain.sh", source, str(limit)],
                   env=env, check=True, capture_output=True)
    sim_args = json.loads((tmp_path / "ddsim.json").read_text())
    reco_args = json.loads((tmp_path / "k4run.json").read_text())
    assert sim_args[sim_args.index("--numberOfEvents") + 1] == str(limit)
    sim_input = sim_args[sim_args.index("--inputFiles") + 1]
    if input_format:
        assert sim_input == str(source)
        assert f"--compactFile={compact}" in reco_args
        assert sim_args[sim_args.index("--compactFile") + 1] == str(compact)
    else:
        assert Path(sim_input).name == "events.stdhep" and sim_input != str(source)
        assert "--detectorModel=TestModel" in reco_args
    assert (root / "outputs/events/events_REC.edm4hep.root").is_file()
