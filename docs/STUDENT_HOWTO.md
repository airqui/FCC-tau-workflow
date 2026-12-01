# FCC-tau student HOW-TO at IFIC

Choose an activity after cloning both repositories.

- **Generator physics.** [Study tau spin in raw records](#workflow-a--generator-level-tau-spin) with TausFCCee.
- **Detector production.** [Run DDSim and official ILD reconstruction](#6-configure-a-student-campaign), then publish the reconstructed data and MC–PFO associations with FCC-tau-workflow.
- **Event inspection.** [Open an existing REC file in GLCED](EVENT_DISPLAY.md) with the official Key4hep example.
- **Reconstructed-particle analysis.** [Run Phase 2B_v4](#12-run-the-phase-2b_v4-catalogue) with TausFCCee. Use the validated 10k reference to skip production.

FCC-tau-workflow produces reconstructed EDM4hep files and MC–PFO association
tables. Product manifests tell TausFCCee which files belong together and
record their source identities, provenance and validation results.
TausFCCee uses those files for its generator and reconstructed-particle
studies, plots and numerical tables.

## 1. Clone the repositories

Open a Bash session on the IFIC submit host with GitHub SSH access. Choose an
empty workspace for code. Keep scientific outputs on Lustre.

```bash
workspace="$HOME/fcc-tau-student"
branch=integration/fcc-tau-benchmark-handover
mkdir "$workspace"
cd "$workspace"
git clone --branch "$branch" git@github.com:airqui/FCC-tau-workflow.git
git clone --branch "$branch" git@github.com:airqui/TausFCCee.git
workflow="$workspace/FCC-tau-workflow"
analysis="$workspace/TausFCCee"
for repo in "$workflow" "$analysis"; do
  git -C "$repo" remote -v
  git -C "$repo" branch --show-current
  git -C "$repo" rev-parse HEAD
done
```

The independent trial used the published handover branch at
`9fec974` in FCC-tau-workflow and `b6741a7` in TausFCCee. Record the
commits you actually use. The trial's setup and scope are summarized in
the [handover record](STUDENT_HANDOVER_PUBLICATION.md).

## 2. Source Key4hep

The November 30, 2026 production uses the following IFIC CVMFS view. Source it
in each new production shell.

```bash
setup=/cvmfs/sft-nightlies.cern.ch/lcg/views/devkey-head/Mon/x86_64-el9-gcc16-opt/setup.sh
source "$setup"
export PYTHONPATH="$workflow/src${PYTHONPATH:+:$PYTHONPATH}"
command -v ddsim k4run
```

The weekday view rotates. A mismatch means the profile no longer describes
the installed build. Keep the historical provenance and use
[Software updates](SOFTWARE_UPDATES.md) to qualify a compatible nightly in
a copy of the profile for new work. Record the actual build, package
revisions and geometry you use.

## 3. Access official ILDConfig

ILDConfig is a separate upstream repository. Use the shared, clean checkout
of the official PR #209 merge at IFIC.

```bash
ildconfig=/lhome/ific/a/airqui/FCC/fcc-tau-dependencies/ILDConfig_official_a6f8532
git -C "$ildconfig" rev-parse HEAD
git -C "$ildconfig" status --short
```

Expect commit `a6f8532be7b7283692bf48601c21b015d65ebe1b` and empty status.
`StandardConfig/production` contains `ddsim_steer.py` and
`ILDReconstruction.py`.

## 4. Select the detector

For this example, keep `detector.model: ILD_FCCee_v01`,
`geometry_version: v01`, and the compact path and checksum from the profile.
The launcher expands `$K4GEO` to the pinned k4geo installation and checks the
same compact for SIM and REC.

```bash
compact="$K4GEO/FCCee/ILD_FCCee/compact/ILD_FCCee_v01/ILD_FCCee_v01.xml"
sha256sum "$compact"
```

The November 30 compact SHA-256 is
`6971c7db932873bf1051a9d250acf06a48ba1952b1f22c157f517719d39d694e`.
Record the model, compact path, checksum, and k4geo revision together.

## 5. Select generator inputs

Use an existing dataset under
`/lustre/ific.uv.es/prj/gl/abehep.flc/FCC/generation/`. The current PYTHIA8
example uses `p8/20261130/hepmc/out_0.hepmc` through `out_99.hepmc`. The
manifest records 1,000 events per file, mapping file index `i` to source ID
`930000000 + i`. Start with `930000000`.

The input manifest records a source's string ID, URI, format, event count
and SHA-256. Use `hepmc3` for ASCII `.hepmc` or `.hepmc3` and `stdhep`
for `.stdhep` or `.stdhep.gz`. The launcher passes HepMC3 directly to DDSim
and decompresses gzip STDHEP in scratch. For a different sample, assign
distinct nine-digit source IDs for the association extractors, match the
sample label and campaign ID in both YAMLs, and keep the IDs stable across
retries.

## Workflow A — Generator-level tau spin

Start with the original November 30 PYTHIA8 HepMC3 inputs for
`P8H_20261130`. The benchmark reads generator records directly.
Use a fresh Bash shell for the RAW analysis and a private writable output
directory. The dated April 8 setup below is the spin analysis environment.

```bash
cd "$analysis"
source /cvmfs/sw.hsf.org/key4hep/releases/2026-04-08/x86_64-almalinux9-gcc14.2.0-opt/key4hep-stack/2026-04-08-i6h4f2/setup.sh
work=$(mktemp -d "${STUDENT_OUTPUT_ROOT:-${TMPDIR:-/tmp}}/tau-spin.XXXXXXXX")
mkdir "$work/mpl"
export MPLCONFIGDIR="$work/mpl" PYTHONDONTWRITEBYTECODE=1
python -B -m pytest -q -p no:cacheprovider tests/test_fcc_tau_spin{,_edm4hep_adapter,_likelihood,_rho}.py \
  tests/test_tau_spin_raw_rec_diagnosis.py tests/test_tau_spin_raw_sparse_summary.py

input=/lustre/ific.uv.es/prj/gl/abehep.flc/FCC/generation/p8/20261130/hepmc
runner=scripts/analysis/benchmark_tau_spin_raw_three_mc.py
python -B "$runner" sample --sample P8 --format hepmc \
  --input "$input/out_0.hepmc" --max-events 1000 --output "$work/pilot.json"
python -B "$runner" summarize_one_sample --input "$work/pilot.json" --output-dir "$work/pilot"
```

Check that the pilot census totals 1,000 events, the angular counts sum to
the inclusive counts, the fits and intervals are within [−1, 1], and the
CSV fits match the JSON. Empty fits should appear as gaps. After these
checks, make a full run in a fresh directory with sufficient space. Its
first 1,000 events are the pilot events.

```bash
python -B "$runner" sample --sample P8 --format hepmc \
  --input "$input" --max-events 100000 --output "$work/full.json"
python -B "$runner" summarize_one_sample --input "$work/full.json" --output-dir "$work/full"
```

Read the pi-only and rho-only angular plots, then check their internal
consistency and the combined and inclusive fits. The production angle uses
the incoming electron and terminal tau-minus in the tau-pair rest frame.
The longitudinal axis and decay polarimeters are compared in the tau rest
frame. The intervals are statistical profile intervals.

Official results live under
`/lustre/ific.uv.es/prj/gl/abehep.flc/FCC/ILD20261130/analysis/tau_spin_raw_{1k,100k}/`.
See the [spin benchmark guide](https://github.com/airqui/TausFCCee/blob/integration/fcc-tau-benchmark-handover/docs/TAU_SPIN_BENCHMARK.md)
for the historical three-generator exercise, exact definitions and a
font-cache workaround.

In TausFCCee, `modules/fcc_tau_spin.py` defines `polarimetric_pi_nu()`,
`polarimetric_rho_nu()`, `boost_four_vector()`, `cos_theta_tau_minus()`,
`tau_minus_longitudinal_axis_in_rest()` and `fit_longitudinal_polarization()`.
In `scripts/analysis/benchmark_tau_spin_raw_three_mc.py`, follow
`raw_events()`, `analyze_sample()` and `fit_payload()`. Outputs are built
by `summarize_one_sample()`, `write_csv()`, `plot_channels()` and `plot_inclusive()`.
The benchmark guide lists the focused spin, rho, likelihood and adapter
tests. Future work could study the longitudinal correlation `C_LL` in
pi–pi, pi–rho, rho–pi and rho–rho decays under a separate scientific definition.

## 6. Configure a student campaign

Choose a writable output directory you are authorized to use. For a small
local test, private host-local scratch is sufficient if there is space.
For shared production or HTCondor, use an allocated Lustre directory that
the workers can access. Ask your IFIC contact for a writable area if you do
not have one yet. Create a private subdirectory under that area as needed.

The example copies the published November 30 profile and input manifest.
The original profile locates ILDConfig relative to the YAML file. In your
copy, set `software.ildconfig_checkout` to the absolute shared checkout
from step 3 before running preflight. Leave the production profile intact.

```bash
# Optionally set STUDENT_OUTPUT_ROOT to a writable directory you have chosen.
scratch_parent="${STUDENT_OUTPUT_ROOT:-${TMPDIR:-/tmp}}"
run=$(mktemp -d "$scratch_parent/fcc-tau-howto.XXXXXXXX")
profile="$run/pythia8_20261130_official.yaml"
cp "$workflow/configs/campaigns/pythia8_20261130_official.yaml" "$profile"
cp "$workflow/configs/campaigns/pythia8_20261130_official.inputs.yaml" "$run/"
sed -i -e "s|^  ildconfig_checkout: .*|  ildconfig_checkout: $ildconfig|" \
  -e 's/^  events_per_source: 1000$/  events_per_source: 15/' "$profile"
export FCC_TAU_PRODUCTION="$run/local"
mkdir "$FCC_TAU_PRODUCTION"
source_id=930000000
```

The copied YAML finds its input manifest beside it. Keep the compact and
official ILD steering paired. The example runs 15 events from one source.
Change the limit in `simulation.events_per_source` for another exercise.
`outputs.root` reads `${FCC_TAU_PRODUCTION}`. Keep `{source_file_id}` in
`outputs.source_directory` so outputs remain separate.
[Campaign fields](RECONSTRUCTION_CHAIN.md#configure-a-campaign-and-preflight-a-pilot)

## 7. Preflight and run DDSim

The preflight checks the software, input hash and unique output mapping.
Run it from the workflow clone, then choose local production or the
[Condor route](#11-run-with-htcondor). If Git reports a missing ILDConfig
directory, check the absolute `ildconfig_checkout` in your copied profile
against step 3.

```bash
cd "$workflow"
python -B scripts/workflow/run_pinned_campaign.py "$profile" --source-id "$source_id"
# Optional local processing after preflight passes
python -B scripts/workflow/run_pinned_campaign.py "$profile" --source-id "$source_id" --run
```

`--run` executes DDSim, REC and canonical REC validation in sequence. It
writes `$FCC_TAU_PRODUCTION/$source_id/outputs/out_0/out_0_SIM.edm4hep.root`
and logs under `$FCC_TAU_PRODUCTION/$source_id/logs/out_0/`. Use a fresh
source directory. The launcher rejects an existing one.

## 8. Read the ILD reconstruction outputs

The official FCC-ee steering runs Clupatra for TPC+SET tracking and
Conformal Tracking for silicon. The official TrackMerger combines those tracks
and the refitter produces `MarlinTrkTracks` for Pandora. RecoMCTruthLinker
runs after Pandora. The matching REC filename ends in
`_REC.edm4hep.root`. Check `rec_relations.json` for a passing receipt and
the SIM and REC checksums.

Downstream analysis uses `MCParticles` for stored truth, `PandoraPFOs`
for reconstructed particles, and `RecoMCTruthLink` for PFO-to-MC candidate
links. The REC validator also checks the supporting inverse, track, cluster
and calorimeter-hit relations.

For visual debugging, follow the [GLCED exercise](EVENT_DISPLAY.md) on a
validated REC file. Run `glced` in an X11 session and use `k4run` with
`$K4MARLINWRAPPER/examples/event_display.py` to read the event and send
it to the viewer. The example comes from the pinned Key4hep environment.

## 9. Extract MC–PFO associations

A PFO may have several MC contributors. L_direct selects an immediate
contributor under the frozen rule. L_ancestor follows that contributor to
its nearest unique selected generator ancestor when resolved. Phase 2B_v4
uses **L_ancestor** for physics plots. Preserve L_direct as the upstream
assignment input and part of the canonical contract.

The Condor wrapper runs both extractors automatically. After a successful
local run from step 7, use these commands in the workflow clone. Keep
`events` equal to the validated count in `rec_relations.json`.

```bash
src="$FCC_TAU_PRODUCTION/$source_id"
rec="$src/outputs/out_0/out_0_REC.edm4hep.root"
direct="$src/L_direct"
ancestor="$src/L_ancestor"
events=15
mkdir "$direct" "$ancestor"
python -B scripts/workflow/extract_truthlink_assignments.py \
  --source-rec "$rec" --linked-rec "$rec" --source-file-id "$source_id" \
  --relation-collection RecoMCTruthLink --expected-events "$events" \
  --assignment-output "$direct/assignments.parquet" \
  --candidate-output "$direct/candidates.parquet" \
  --summary-output "$direct/extraction_summary.json" --checksum-linked-rec
python -B scripts/workflow/extract_lancestor_assignments.py \
  --source-rec "$rec" --sample P8H_20261130 --source-file-id "$source_id" \
  --expected-events "$events" --direct-assignment "$direct/assignments.parquet" \
  --ancestor-output "$ancestor/assignments.parquet" --summary-output "$ancestor/summary.json"
```

## 10. Publish reconstruction and association data

The REC EDM4hep file contains the reconstructed PFOs, stored MC particles
and candidate truth links. The assignment tables record the direct MC
contributor (`L_direct`) and the selected generator ancestor when resolved
(`L_ancestor`). Each source manifest inventories the input, REC,
assignment files and receipts for one source. The campaign manifest gathers
those entries in `products.yaml` for TausFCCee.

Event keys are `(sample, source_file_id, event_in_file)` and PFO keys add
`pfo_index`. Keep source IDs stable across retries. The zero-based event
position refers to the source file, independent of stored EDM event numbers.
Keep zero-PFO events in the event inventory. Validation receipts record
the checks and results for a particular set of files.

For the shared November 30 production, the campaign maintainer follows the
[Lustre runbook](/lustre/ific.uv.es/prj/gl/abehep.flc/FCC/ILD20261130/README.md).
Its `bash validate.sh 10k` and `bash validate.sh 100k` entry points publish
source and aggregate products after the corresponding jobs and any required
transfer have succeeded. Those entry points are campaign-specific.

For a student campaign, use the reusable publisher after each selected
source passes REC and both extractors. For batch outputs, first export
`FCC_TAU_PRODUCTION="$batch"`. Repeat `--source-id` for each successful
source in that root. Use a fresh publication directory.

```bash
cd "$workflow"
published="$FCC_TAU_PRODUCTION/manifests"
python -B scripts/workflow/publish_campaign_products.py "$profile" \
  --production-root "$FCC_TAU_PRODUCTION" --source-id "$source_id" \
  --output-dir "$published"
manifest="$published/products.yaml"
python -B scripts/validation/validate_contracts.py --product-manifest "$manifest"
```

The publisher validates input and output provenance, artifact hashes, REC
collections and the complete assignment inventory against the frozen rules.
It writes source manifests under `manifests/<source_id>/` and the aggregate
and `interface_validation.json` at the publication root.

Use the checks that fit the task:

- **Inspect a manifest.** `validate_contracts.py --product-manifest FILE`
  checks the schema, required file paths, assignment columns and recorded
  sample/source IDs in the tables. It does not recompute product checksums
  or validate MC indices in REC. The TausFCCee `load_sample()` adapter
  additionally checks the assignment joins against the REC PFO inventory.
- **Publish a dataset for reuse.** The publisher verifies the recorded
  checksums, REC collections and assignment inventory. Keep its receipts
  next to the manifest.
- **Run Phase 2B.** The existing collector automatically checks the
  manifest against its interface receipt, hashes the REC, assignment tables
  and source association receipts it reads, and checks event counts, PFO
  keys and selected ancestor MC indices. There is no separate Phase 2B
  validation run to perform before changing a plot or trying a selection.

## 11. Run with HTCondor

Use the official one-source-per-job wrapper in an IFIC submit shell with
network-interface visibility. The checkout, copied profile, input files
and output paths must be visible to the workers. Use a fresh shared
directory. The template requests eight CPUs, 4 GiB of memory and 2 GiB
of scratch per job. Condor manages scheduling.

```bash
: "${STUDENT_SHARED_ROOT:?Set this to an authorized writable Lustre directory}"
batch=$(mktemp -d "$STUDENT_SHARED_ROOT/fcc-tau-batch.XXXXXXXX")
cp "$profile" "$batch/"
cp "$(dirname "$profile")/pythia8_20261130_official.inputs.yaml" "$batch/"
profile="$batch/pythia8_20261130_official.yaml"
mkdir "$batch/condor-log"
printf '%s\n' "$source_id" > "$batch/sources.txt"
cd "$workflow"
args=(-append "repo_root=$workflow" -append "campaign=$profile"
      -append "key4hep_setup=$setup" -append "production_root=$batch"
      -append "log_dir=$batch/condor-log" -append "queue_file=$batch/sources.txt"
      "$workflow/condor/templates/pythia8_20261130_official.sub")
condor_submit -dry-run "$batch/condor-log/dry-run.classads" "${args[@]}"
# Submit only after inspecting the ClassAds.
condor_submit "${args[@]}"
```

If the dry run reports `Failed to determine my IP address`, use an IFIC
submit shell with normal network-interface access. To check the local
configuration without Condor, run
`bash condor/wrappers/run_pinned_campaign_job.sh "$profile" "$setup" "$batch" "$source_id" --check-only`
from the workflow clone.

Record the returned cluster ID. For an individual job, use its cluster and
process ID separated by a dot.

```bash
cluster=YOUR_CLUSTER_ID
job="$cluster.0"
condor_q "$cluster"
condor_q "$job" -af JobStatus HoldReason
condor_history "$job" -limit 1 -af JobStatus ExitBySignal ExitCode
```

Look in `condor-log/<source>.<cluster>.<proc>.{out,err,log}` and the source
stage logs. Preserve failed outputs and diagnose the first error. Retry only
affected sources with a reduced queue and fresh output root. If REC already
passed, reuse it for failed extraction in fresh assignment paths. Select
one passing artifact set per source, then resume publication from step 10.
Aggregation runs once after the workers finish.

## 12. Run the Phase 2B_v4 catalogue

Start with the validated historical 10k manifest and its matching interface
receipt. The command follows the
v4 reproduction guide (`/lhome/ific/a/airqui/FCC/pythia8_pr209_10k_psbc35/analysis/phase2b_v4/REPRODUCE.md`).
Use a fresh Bash shell for the recorded analysis environment and choose a
writable output directory with room for the plots and tables. If the
recorded `Thu` build has rotated out, check a compatible replacement
against the existing input. Record the environment used for the replay.
[Software updates](SOFTWARE_UPDATES.md)

```bash
analysis="$HOME/fcc-tau-student/TausFCCee"
cd "$analysis"
source /cvmfs/sft-nightlies.cern.ch/lcg/views/devkey-head/Thu/x86_64-el9-gcc16-opt/setup.sh
reference10k=/lhome/ific/a/airqui/FCC/pythia8_pr209_10k_psbc35
v4="$reference10k/analysis/phase2b_v4"
replay=$(mktemp -d "${STUDENT_OUTPUT_ROOT:-${TMPDIR:-/tmp}}/phase2b-v4.XXXXXXXX")
mkdir "$replay/matplotlib"
config="$v4/CONFIG.yaml"
MPLCONFIGDIR="$replay/matplotlib" XDG_CACHE_HOME="$replay" \
  OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  python -B scripts/analysis/run_phase2b_catalogue.py \
    --config "$config" \
    --manifest "$reference10k/manifests/products.yaml" \
    --interface-receipt "$reference10k/manifests/interface_validation.json" \
    --output-dir "$replay/catalogue"
```

The reference v4 publication contains 57 inclusive and 57 fiducial PNGs,
84 CSV tables and eight Parquet datasets. The YAML
controls the observables' binning and cut thresholds. `selections.inclusive`
is uncut. The reference fiducial selection uses strict `p > 1 GeV` and
`|cos θ| < 0.95`. The catalogue covers selected MC and Pandora PFO
kinematics, L_ancestor matching and response, photon origin, Pandora-type
efficiency and purity, and terminal tau decay categories and daughters.

## 13. Reuse a validated production

The historical 10k above is the starting point for plotting, changing cuts,
and checking analysis modifications. It already includes a final canonical
product manifest and matching interface receipt. Start there whenever you
only need plots.

For the November 30 production, look for
`validation_100k/products.yaml` and the paired receipt under
`/lustre/ific.uv.es/prj/gl/abehep.flc/FCC/ILD20261130/` after publication.
The presence of REC files alone does not establish 100k validation. Use a
passing receipt supplied by the publisher. The v4 runner accepts both the
historical receipt and the Lustre writer's equivalent fields, and checks
the exact manifest checksum, sample, source totals and zero-PFO identities.

## Developing and extending TausFCCee analyses

Find the data stage that owns your change before editing the renderer.
These paths are relative to the TausFCCee clone unless marked otherwise.

| Task | Implementation |
| --- | --- |
| Start the catalogue | `scripts/analysis/run_phase2b_catalogue.py`, `main()` and `load_config()`. A v4 YAML dispatches to `run_refinement()` in `scripts/analysis/run_phase2b_refinement.py`. |
| Load manifests and bind assignments | `modules/fcc_workflow_interface.py`, `load_product_manifest()` and `read_association_table()`. `scripts/analysis/run_phase2a_performance.py`, `per_event_assignments()`, checks source IDs, sample, REC path and PFO keys. |
| Select MC and PFOs | `run_phase2a_performance.py`, `collect()`, reads `MCParticles` and `PandoraPFOs`. `modules/fcc_truth_definitions.py`, `selected_truth_particle()`, applies the selected generator truth definition. `RefinementInventory.event()` records truth and PFO observables; `tau_rows()` in the Phase 2A script builds terminal tau rows. |
| Assign and match | In FCC-tau-workflow, `scripts/workflow/extract_lancestor_assignments.py` uses `assign_selected_ancestor()` in `src/fcc_tau_workflow/truthlink_ancestor_assignment.py`. In TausFCCee, `collect()` groups by ancestor; `modules/fcc_mc_comparison.py`, `strict_outcome()`, ranks representatives. Exclusive response requires a single linked PFO plus the charge or photon-type checks in `collect()`. |
| Classify photons | `run_phase2b_refinement.py`, `RefinementInventory.event()` and `classify_photon()`, derive and record origin using `descriptive_photon_origin()` and `photon_origin_v1()` from `modules/fcc_truth_definitions.py`. |
| Apply cuts and bin observables | `configs/analysis/fcc_performance_catalogue_v4.yaml` or the supplied `CONFIG.yaml` sets `selections`, `bins` and `response`. `selection_specs()`, `accepted()`, and `selection_tables()` in `run_phase2b_refinement.py` validate and apply cuts. The same file builds origin and residual tables; `modules/fcc_catalogue_v3.py`, `pandora_matrices()`, builds efficiency and purity inputs. |
| Review matching efficiencies, response and tau decays | `matching_tables()` and `response_row()` in `run_phase2a_performance.py` build efficiencies and response quantities. `binned_matches()` and `residual_tables()` in `run_phase2b_refinement.py` summarize them. `modules/fcc_mc_comparison.py`, `classify_terminal_tau()`, classifies decays. `tau_rows()` records charged and neutral kaon tree flags, and the refinement runner's `v3_tables()` summarizes their exclusive categories. |
| Write numbers and PNGs | `run_phase2b_catalogue.py`, `write_outputs()`, writes CSV summaries and Parquet data. `modules/fcc_performance_refinement_plots.py`, `render_refinement()`, generates PNGs from tables and registers figures for `write_documents()`. |

For a configuration-only change, copy the v4 YAML to your work directory
and adjust a cut, bin edge or display range already read by the runner. For
example, change the fiducial momentum threshold from 1 to 1.5 GeV.

```bash
cp "$v4/CONFIG.yaml" "$replay/fiducial-p1p5.yaml"
sed -i 's/^    p_min_gev: 1\.0$/    p_min_gev: 1.5/' "$replay/fiducial-p1p5.yaml"
```

Repeat step 12 with `--config "$replay/fiducial-p1p5.yaml"` and
`--output-dir "$replay/catalogue-p1p5"`. Compare the inclusive tables with
the baseline and check the fiducial counts, thresholds and PASS status in
`OUTPUT_VALIDATION.json`. This uses the existing 10k events throughout.

For a new observable, add it where the event inventory is built, define its
units and selected population, and make a numerical table before adding a
figure. For a new rendering of an existing table, keep the changes in the
plot module and register the figure with the appropriate catalogue entry.
Use the same validated manifest and receipt, a fresh output directory, and
compare unaffected table counts before reviewing the PNG. Keep association
rules and selection definitions fixed unless the analysis explicitly
requires a scientific change.

Use the v4 PLOT_CATALOG.md (`/lhome/ific/a/airqui/FCC/pythia8_pr209_10k_psbc35/analysis/phase2b_v4/PLOT_CATALOG.md`),
PLOT_GALLERY.md (`/lhome/ific/a/airqui/FCC/pythia8_pr209_10k_psbc35/analysis/phase2b_v4/PLOT_GALLERY.md`)
and REPRODUCE.md (`/lhome/ific/a/airqui/FCC/pythia8_pr209_10k_psbc35/analysis/phase2b_v4/REPRODUCE.md`).
The supplementary `Guia_FCC_tau_Phase2B_v3.pdf` explains the 57 inclusive/fiducial plot
families using v3 angular binning. Ask the maintainer for the shared copy.
Use it for definitions and use v4 for current figures and numerical results.
The catalogue runner produces the plots, tables and Markdown guides.

## Software updates and troubleshooting

- Follow [Software updates](SOFTWARE_UPDATES.md) for a separate pinned stack
  and geometry. Keep the production pins and qualify updates in a new scope.
- Check the first failing stage in the source logs. The
  [workflow troubleshooting guide](TROUBLESHOOTING.md) covers stage failures.
- Check that the receipt belongs to the exact aggregate manifest before
  investigating analysis results.
- For X11, collection or geometry issues, see [glced troubleshooting](EVENT_DISPLAY.md#troubleshoot).

## Independent trial checklist

- Start from fresh clones at the published handover revisions.
- Source the recorded Key4hep setup and check the shared official ILDConfig.
- Copy the campaign and input YAMLs, choose a writable scratch directory
  and pass the source preflight.
- Dry-run the one-source Condor example. Optionally run a very short local
  SIM/REC exercise in a fresh root. A tiny sample can leave a required
  relation empty and fail production validation; keep the receipt and logs.
- Use the historical 10k product manifest and matching receipt for the
  v4 plots. Check the inclusive and fiducial outputs and validation report.
- Replay spin from the retained JSONs and open one existing event in GLCED
  with the official k4MarlinWrapper example.
- Report missing checkout files, expired software pins, incompatible
  receipts or undocumented steps before changing the workflow.
