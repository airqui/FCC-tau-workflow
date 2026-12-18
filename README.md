# FCC-ee ILD tau workflow

This repository produces ILD reconstructed events and MC–PFO associations
for FCC-ee tau studies. The standard `RecoMCTruthLink` collection records
candidate contributors. `L_direct` selects the immediate MC contributor
and `L_ancestor` maps it to the nearest unique selected generator ancestor
when resolved. Product manifests record which REC files and assignment
tables belong together so TausFCCee can use them consistently.

The historical chain uses Key4hep `2026-08-21`, detector
`ILD_FCCee_v01`, and ILDConfig commit
`279b180a88597e45dfaf84f35d1b8b5358300079`.

## Start here

- [Student HOW-TO at IFIC](docs/STUDENT_HOWTO.md) covers the official ILD
  exercises for generator records, reconstructed events and MC–PFO associations.
- [Production and reproducibility](docs/PRODUCTION_AND_REPRODUCIBILITY.md)
  covers campaign publication, HTCondor and catalogue reproduction.
- [Generator-level tau spin](docs/STUDENT_HOWTO.md#3-tau-y-polarización-a-nivel-generador)
  starts from the raw generator samples.
- [Event display with glced](docs/EVENT_DISPLAY.md) opens an existing REC file.
- [Software updates](docs/SOFTWARE_UPDATES.md) explains how to qualify
  and pin a Key4hep and ILDConfig update.
- [Published handover record](docs/STUDENT_HANDOVER_PUBLICATION.md)
  records the baseline and external dependencies used in the independent trial.
- [Quick start](docs/QUICKSTART.md): one-file golden path and safe checks.
- [Reconstruction chain](docs/RECONSTRUCTION_CHAIN.md): frozen SIM/REC setup,
  validation, and the two truth-link production modes.
- [Truth linking and assignment](docs/TRUTH_LINKING_AND_ASSIGNMENT.md):
  RecoMCTruthLinker, packed weights, L_direct, L_ancestor, and contracts.
- [Data contracts](docs/DATA_CONTRACTS.md): canonical campaign, input, and
  product manifests plus standard `RecoMCTruthLink` policy.
- [Datasets and provenance](docs/DATASETS_AND_PROVENANCE.md): W, P8C, P8O,
  campaign inventory, storage, and reproducibility.
- [Troubleshooting](docs/TROUBLESHOOTING.md): known failure symptoms and fixes.

## Repository structure

- `scripts/workflow/`: environment, SIM/REC, linker, and product extractors.
- `scripts/validation/`: maintained static and campaign-output checks.
- `src/fcc_tau_workflow/`: frozen L_direct/L_ancestor decision modules and the
  association contract.
- `configs/`: validated environment, detector, campaigns, and truth-link rules.
- `condor/templates/` and `condor/wrappers/`: batch descriptions and executable
  entry points.
- `tests/`: unit tests and small synthetic manifests.
- `provenance/`: source mapping and checksums.

## Boundary with TausFCCee

This repository does **not** contain high-level tau physics analysis, G
geometric matching, HitAnalysis, or scientific plots. Those live in the
separate `TausFCCee` analysis repository.

The interface between the repositories is data only: this workflow exports
REC files, manifests, and L_direct/L_ancestor Parquet products; TausFCCee reads
those products. There are no Python imports or absolute paths between clones.

## Dependencies and validation

Key4hep supplies ROOT, podio, EDM4hep, `ddsim`, `k4run`, and the ILD stack; pip
does not install them. The Key4hep Python prefix is read-only, so create the
documented external virtual environment after sourcing the stack, then install
only this package:

```bash
export FCC_TAU_DEPENDENCY_ROOT="$PWD/../fcc-tau-dependencies"
python -m venv --system-site-packages "$FCC_TAU_DEPENDENCY_ROOT/venv"
source "$FCC_TAU_DEPENDENCY_ROOT/venv/bin/activate"
python -m pip install --no-build-isolation -e .
```

For repository-only validation that does not run production:

```bash
python scripts/validation/validate_contracts.py
python -m pytest -q tests/unit
(cd "$(git rev-parse --show-toplevel)" && \
  sha256sum --check configs/truthlink/code_checksums.sha256)
```
