# Reconstruction chain

## Purpose and frozen configuration

The maintained production path converts generator STDHEP input into an
EDM4hep simulation file (SIM), then reconstructs that SIM into an EDM4hep REC.
RecoMCTruthLinker later records PFO-to-MC candidate contributors; L_direct
selects an immediate contributor and L_ancestor maps it to nearest unique
selected generator-level ancestry.
The configuration validated for this repository is:

| Item | Frozen value |
|---|---|
| Key4hep | `2026-08-21` |
| Detector | `ILD_FCCee_v01` |
| ILDConfig | `279b180a88597e45dfaf84f35d1b8b5358300079` |
| Geometry SHA-256 | `ab48a78ef69f6ee417233e34cffa75a0fd41742fb02130c57303f402abd87e29` |
| Physics list | `QGSP_BERT` |
| Range cut | `0.1 mm` |
| Minimum kinetic energy | `1 MeV` |
| Geant4 decays | disabled |
| Saved process | `Decay` |
| Crossing-angle boost | `15e-3 rad` |

The machine-readable authorities are
`configs/detector/ild_fccee_v01.yaml`,
`configs/environments/key4hep_2026-08-21.yaml`, and
`configs/detector/ILDConfig.commit`.

## Environment

```bash
export FCC_TAU_DEPENDENCY_ROOT="$PWD/../fcc-tau-dependencies"
scripts/workflow/bootstrap_ildconfig.sh
source scripts/workflow/env.sh
python scripts/validation/validate_contracts.py
```

Key4hep, ROOT, podio, EDM4hep, DD4hep, `ddsim`, `k4run`, and the ILD software
stack are external dependencies. The editable package is installed in the
`--system-site-packages` virtual environment shown in the quick start; pip
cannot install the validated Key4hep stack, and the CVMFS Python prefix is
read-only.

## STDHEP to SIM

`scripts/workflow/run_chain.sh` executes these maintained SIM semantics from
the ILDConfig production directory. The excerpt below documents the command
assembled by the wrapper; its shell variables are wrapper internals, so use
the copy-paste entry point in [Quick start](QUICKSTART.md#4-produce-sim-and-rec-from-one-stdhep-file):

```text
ddsim --steeringFile ddsim_steer.py \
  --compactFile "$COMPACT_FILE" \
  --inputFiles "$LOCAL_INPUT" \
  --outputFile "$SIM_FILE" \
  --numberOfEvents "$N_EVENTS" \
  --crossingAngleBoost 15.e-3
```

This command performs real simulation and writes a SIM. Compressed STDHEP is
first checked with `gzip -t` and decompressed into the configured temporary
area. Verify the input and output paths before running it. The steering file
pins the physics list, range cut, kinetic-energy threshold, Geant4-decay
behavior, and saved process listed above.

## SIM to REC

The same wrapper executes the following explanatory command excerpt (again,
use the Quick-start wrapper rather than supplying these internal variables):

```text
k4run ILDReconstruction.py \
  --detectorModel=ILD_FCCee_v01 \
  --inputFiles="$SIM_FILE" \
  --outputFileBase="$OUTPUT_BASE" \
  --num-events=-1
```

This command performs real reconstruction and writes a REC. In reconstruction,
`--num-events=-1` means process every event already present in the SIM; it does
not request a new generator event count. The SIM-to-REC-only wrapper for Pythia
input executes the same command and verifies that the SIM and REC event counts
agree.

## Validation after each stage

### SIM

WHAT: confirm a non-empty, readable EDM4hep file with the requested number of
events.

```bash
export SIM_FILE=/path/to/output_SIM.edm4hep.root
test -s "$SIM_FILE"
podio-dump -e 0 "$SIM_FILE"
```

Check the command exit code and `ddsim.log`/`metrics.txt`, then confirm
`MCParticles` and the expected simulated tracker/calorimeter hit collections.
The campaign wrapper records the requested event count and SIM size. A missing
collection is a failed input for reconstruction, not a reason to rename the
collection in the workflow.

### REC

```bash
export REC_FILE=/path/to/output_REC.edm4hep.root
test -s "$REC_FILE"
podio-dump -e 0 "$REC_FILE"
```

Confirm readability, event-count preservation, `MCParticles`, `PandoraPFOs`,
`MarlinTrkTracks`, and `PandoraClusters`. The REC-only linker also needs the
simulated-hit and tracker-hit relation collections declared in
`scripts/workflow/run_truthlink_linker_v1.py`. For a campaign inventory:

```bash
export DATA_ROOT=/path/to/stdhep
export OUTPUT_ROOT=/path/to/campaign/outputs
scripts/validation/validate_outputs.sh "$DATA_ROOT" "$OUTPUT_ROOT"
```

This inventory check reports non-empty REC, partial SIM/REC, and missing
outputs. It does not replace `podio-dump` or the per-job event-count checks.

## Truth-link production modes

### Mode A — current validated mode

**Status: VALIDATED / SUPPORTED**

```text
SIM
 -> REC
 -> REC-only RecoMCTruthLinker
 -> REC with RecoMCTruthLinkTruthlinkV1
 -> L_direct
 -> L_ancestor
```

The validated `ILD_FCCee_v01` REC production did not contain useful populated
`RecoMCTruthLink` relations. Existing REC files do contain the MCParticles,
PFOs, tracks, clusters, simulated hits, and relations needed to run the linker
after reconstruction. Historical REC therefore does not require another
`ddsim` or reconstruction pass. The maintained Mode-A entry point is
`condor/wrappers/run_truthlink_assignment_job.sh`; it creates a temporary
truth-linked REC and extracts L_direct. L_ancestor is then produced by
`condor/wrappers/run_lancestor_job.sh`.

### Mode B — future integrated mode

**Status: SUPPORTED DESIGN / NOT YET REGRESSION-VALIDATED**

```text
SIM
 -> ILD reconstruction including RecoMCTruthLinker in the same job
 -> REC already containing canonical RecoMCTruthLink
 -> L_direct
 -> L_ancestor
```

This mode has not passed the required A/B regression and must not be advertised
as validated production. L_direct and L_ancestor semantics must remain
identical.

The promotion gate starts from the same SIM and compares standard REC plus the
post-linker against an integrated-linker REC. It requires:

- the same event count;
- unchanged pre-existing REC content;
- identical `PandoraPFOs`, tracks, and clusters;
- identical PFO-to-MC candidate endpoints and weights after accounting for the
  explicitly declared historical/canonical collection name;
- identical packed weights;
- identical L_direct output;
- identical L_ancestor output.

Only a passing A/B validation can promote Mode B to `VALIDATED`.

### Future campaign contract

For new campaigns, `RecoMCTruthLink` is mandatory and there is no implicit
fallback to `RecoMCTruthLinkTruthlinkV1`. Production orchestration must record
whether links were created during reconstruction or by validated
postprocessing, verify the declared collections, and fail closed when the
canonical collection is missing. Historical Mode-A products remain readable
only through the explicit legacy profile. See [Data contracts](DATA_CONTRACTS.md).

For the relation and assignment semantics, continue with
[Truth linking and assignment](TRUTH_LINKING_AND_ASSIGNMENT.md).

## Pinned PR #209 micro-smoke

The opt-in campaign `configs/campaigns/ild_pr209_smoke.yaml` selects the
2026-11-26 LCG `devkey-head` build, the detached ILDConfig PR #209 checkout, and
the corrected `ILD_FCCee_v01` compact. The `Thu` view rotates. Preflight checks
the setup and externals hashes, all four package revision records, the compact
hash, the clean ILDConfig checkout and exact HEAD, and CLI resolution.

From the workflow repository root, run the configuration-only preflight:

```bash
source /cvmfs/sft-nightlies.cern.ch/lcg/views/devkey-head/Thu/x86_64-el9-gcc16-opt/setup.sh
python -B scripts/workflow/run_pinned_campaign.py configs/campaigns/ild_pr209_smoke.yaml
```

For the future event smoke, use a canonical `fcc_tau_input_manifest_v1` for
campaign `ild_pr209_smoke`, sample `W`, and a checksummed generator STDHEP
source. Use its existing stable source ID. A fresh micro-SIM is produced with
the same compact used by upstream REC. Historical SIM files require verified
geometry provenance before reuse.

```bash
export FCC_TAU_INPUT_MANIFEST=/absolute/path/to/inputs.yaml
export FCC_TAU_PRODUCTION=/absolute/path/to/new-smoke-output
python -B scripts/workflow/run_pinned_campaign.py configs/campaigns/ild_pr209_smoke.yaml \
  --run --source-id "$SOURCE_ID" --events 3
```

This command runs `run_chain.sh` using upstream `ILDReconstruction.py` at 91 GeV.
It stores SIM, REC and logs under the stable source directory and refuses
to reuse that directory. The isolated steering working directory keeps runtime
logs out of the pinned checkout.

The post-run check compares SIM and REC event counts and headers, then records
zero-based identities from the selected input-manifest source. It checks the
seven V2 relations for collection presence, payload, endpoint membership and
finite weights, and compares the endpoint pairs for inverse relations. Empty
collections are reported separately because a placeholder and a genuinely
empty collection cannot be distinguished from persisted contents alone. The
smoke requires some link payload for each relation across the sample. If a
relation has no payload, inspect the receipt and the upstream producer.
Single-producer configuration is established by the pinned upstream steering.
The count and link checks do not replace the integrated-mode regression gate.

The validation receipt records input-manifest and artifact hashes. Final V2
`products.yaml` is produced only after the required L_direct and L_ancestor
products and provenance are available.

### Configure a campaign and preflight a pilot

Use `configs/campaigns/pythia8_pr209_pilot.yaml` as a starting profile.

- Set `input_manifest` to a canonical input manifest. Paths can be absolute,
  relative to the campaign YAML, or supplied through an environment reference
  such as `${FCC_TAU_INPUT_MANIFEST}`. Keep the manifest's campaign and sample in
  sync with the profile. Give each source its established string
  `source_file_id`, path, format, SHA-256, and event count when known.
- Use `format: hepmc3` for ASCII `.hepmc` or `.hepmc3` files, or
  `format: stdhep` for `.stdhep` and `.stdhep.gz`. If the campaign sets
  `simulation.input_format`, it must match the selected source. DDSim reads
  HepMC3 directly. The launcher decompresses gzip STDHEP in its scratch area.
- Set `simulation.events_per_source` or override it with `--events N`. Use
  a positive integer within the available source count. The default for
  profiles without this setting is three events. Each invocation selects one
  source by `--source-id`.
- Under `software`, set `key4hep_setup` and `setup_sha256`,
  `lcg_externals_manifest` and `lcg_externals_sha256`, and the expected
  `package_revisions`. Set `ildconfig_checkout` and `ildconfig_commit` to the
  selected clean checkout and exact revision.
- Under `detector`, set `model`, `geometry_version`, `compact_file` and
  `compact_sha256`. The compact path can use `$K4GEO/` or a local absolute
  or profile-relative path. Its XML basename must match the model accepted by
  the selected upstream ILDConfig. SIM and REC use the same checked compact.
- Set `outputs.root`, or export `FCC_TAU_PRODUCTION` for a profile that
  references it. Keep `{source_file_id}` in `outputs.source_directory` so
  each source has separate outputs, logs and its own validation receipt.

After sourcing the selected Key4hep setup, test a small pilot without
`--run`. Including a source ID checks that input's format, checksum and event
scope, and checks that the source output directory is unused. Preflight
creates no production output.

```bash
export FCC_TAU_PRODUCTION=/lhome/ific/a/airqui/FCC/pythia8_pr209_pilot_20261127
pilot=configs/campaigns/pythia8_pr209_pilot.yaml
python -B scripts/workflow/run_pinned_campaign.py "$pilot" --source-id 910000000
python -B scripts/workflow/run_pinned_campaign.py "$pilot" --source-id 910000001
```

The pilot profile requests 15 events per source. Add `--run` only when ready
to process the preflighted inputs. Verify the two source receipts and the
resulting association products before scaling up. The receipt records the
requested limit and the actual zero-based event list only after the SIM/REC
event-count check succeeds.
