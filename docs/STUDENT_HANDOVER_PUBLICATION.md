# Publish the student handover

The working branches are `integration/fcc-tau-benchmark-handover` in both
repositories. Check Git status before staging. At handover, the local
branches had no corresponding fetched `origin` references. The local base
commits were `6dfb410889bd29ac3ce639b71c0752ed2a1a957d` for the workflow and
`e10fbcf5a5e321bd655410159259813fffaac233` for TausFCCee.

| Scope | Publication state |
| --- | --- |
| Official SIM/REC and assignments | `run_pinned_campaign.py`, canonical REC validation, both extractors and V2 schema are tracked. The local worktree support in `scripts/workflow/env.sh` and optional telemetry change in `run_chain.sh` are modified tracked files. The official campaign YAMLs, Condor template, wrapper and queues need publication. |
| Reusable V2 publishing | `scripts/workflow/publish_campaign_products.py` needs publication. It reuses the validated assignment rules and campaign checks without depending on scripts in historical output directories. |
| Raw tau spin | The benchmark runner, physics module, documentation and focused tests are tracked. The reproduction guide has a local documentation update. |
| GLCED event display | The official k4MarlinWrapper example is supplied by Key4hep. Keep `TausFCCee/EventDisplay/ced_edm4hep.py` out of this publication. Existing display code and the August audit are retained. |
| Phase 2B_v4 | The catalogue runner, its Phase 2A and refinement helpers, plot modules, versioned config YAMLs and catalogue tests need publication. The shared V2 module has a tracked receipt-loader change. Its focused receipt tests need publication. |
| Student docs | `README.md` is modified. The HOW-TO, software updates, display instructions and this checklist need publication. Review existing Quickstart, reconstruction runbook and test changes independently. |

Keep CVMFS installations, shared ILDConfig, generator inputs, the retained
spin JSONs under `TausFCCee/artifacts/`, ROOT products, Condor logs, validation
outputs, generated catalogue directories and archives outside Git. The
protected historical untracked `run_integrated_reco_truthlink.py` is
outside this publication set. Review any pre-existing changes to the
TausFCCee MC comparison configuration and notes before including them.
`Guia_FCC_tau_Phase2B_v3.pdf` is supplementary and its shared location was
not confirmed. The v4 catalogue, gallery and reproduction guide are
available in the validated 10k reference directory.

## Suggested commit groups for manual review

From `/lhome/ific/a/airqui/FCC`, run these groups individually after reviewing
the named files. Review each staged diff before committing.

```bash
git -C FCC-tau-workflow add -- scripts/workflow/env.sh scripts/workflow/run_chain.sh \
  configs/campaigns/pythia8_20261130_official.yaml \
  configs/campaigns/pythia8_20261130_official.inputs.yaml \
  condor/templates/pythia8_20261130_official.sub condor/wrappers/run_pinned_campaign_job.sh \
  condor/queues/pythia8_20261130_10k.txt condor/queues/pythia8_20261130_remaining90k.txt
git -C FCC-tau-workflow diff --cached
git -C FCC-tau-workflow commit -m "Publish the official ILD production profile and worker"

git -C FCC-tau-workflow add -- scripts/workflow/publish_campaign_products.py
git -C FCC-tau-workflow diff --cached
git -C FCC-tau-workflow commit -m "Publish validated V2 products from a selected campaign"

git -C TausFCCee add -- modules/fcc_workflow_interface.py modules/fcc_catalogue_v3.py \
  modules/fcc_performance_catalogue_plots.py modules/fcc_performance_refinement_plots.py \
  scripts/analysis/run_phase2a_performance.py scripts/analysis/run_phase2b_catalogue.py \
  scripts/analysis/run_phase2b_refinement.py configs/analysis/fcc_performance_catalogue_v{1,2,3,4}.yaml \
  tests/test_fcc_performance_catalogue.py tests/test_fcc_interface_receipt.py
git -C TausFCCee diff --cached
git -C TausFCCee commit -m "Publish Phase 2B catalogue and accept validated Lustre receipts"

git -C TausFCCee add -- docs/TAU_SPIN_BENCHMARK.md
git -C TausFCCee diff --cached
git -C TausFCCee commit -m "Update spin benchmark reproduction"

git -C FCC-tau-workflow add -- README.md docs/STUDENT_HOWTO.md docs/SOFTWARE_UPDATES.md \
  docs/EVENT_DISPLAY.md docs/STUDENT_HANDOVER_PUBLICATION.md
git -C FCC-tau-workflow diff --cached
git -C FCC-tau-workflow commit -m "Document the independent IFIC student workflows"
```

The reconstruction runbook also describes the earlier PR #209 study.
If publishing its existing local edits, review that material as a separate
group with its two `pythia8_pr209_{1k,10k}` profiles and input manifests,
`condor/templates/pythia8_pr209_10k.sub` and `condor/queues/pythia8_pr209_10k.txt`.
The student example uses the November 30 conventional template.

After manual publication, verify both remote branches from a fresh clone.
Follow the HOW-TO using a personal Lustre root. Start with spin from the
retained summaries and Phase 2B_v4 from the historical 10k V2 manifest.
Run the no-event preflight and one-source Condor dry run, try a short
SIM/REC and publication exercise, and open an existing event in GLCED
using the official k4MarlinWrapper example from an X11 session.
Use the exact pinned environments recorded for each
exercise. Report missing dependencies and expired pins at the step where
they appear.
