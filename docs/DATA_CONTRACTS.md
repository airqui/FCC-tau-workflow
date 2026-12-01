# FCC-tau data contracts

## Campaign and product inventories

Future campaigns use three YAML documents with distinct purposes:

| Document | Schema | Purpose |
|---|---|---|
| campaign configuration | `fcc_tau_campaign_config_v1` | intended software, detector, reconstruction, inputs, outputs, and validation |
| input manifest | `fcc_tau_input_manifest_v1` | stable, order-independent source inventory |
| product manifest | `fcc_tau_workflow_product_manifest_v2` | produced artifacts, scientific versions, provenance, and validation status |

The association interface is `fcc_tau_association_v2`. Product manifests
tell TausFCCee which EDM4hep REC file and assignment tables to read
together. The REC file holds reconstructed PFOs, the MC particles and the
candidate relations. `L_direct` records the immediate MC assignment and
`L_ancestor` maps it to selected generator ancestry when resolved. Source
manifests describe individual inputs and outputs. A campaign manifest
gathers the source inventories and links to validation receipts that
record the checks and results. The interface preserves the
scientific definitions `truthlink_assignment_v1`,
`truthlink_ancestor_assignment_v1`, and `selected_truth_v1`.

Examples are under `configs/examples/`. `manifest_status: intermediate` may
describe an explicitly incomplete processing stage. A `final_validated`
manifest is strict: each source requires event counts, input and REC
provenance, REC collection inventory, assignment versions and Parquet paths,
artifact checksums or receipts, and a passing validation receipt.

## Identity

The event key is `(sample, source_file_id, event_in_file)`. `event_in_file` is
the zero-based position in the declared source file and is independent of an
event number stored in an EDM4hep header. PFO and truth identities append
`pfo_index` and `mc_index`, respectively. Source IDs are stable manifest data;
they are never derived from file-list order.

## Truth-relation policy

`standard_reco_mc_truth_link_v1` is the only profile for new campaigns. Its
primary PFO-to-MC collection is `RecoMCTruthLink`; the production method is
recorded separately and does not alter the collection name. The configured
`RecoMCTruthLinker` producer with `FullRecoRelation=true` declares:

| Collection | Direction | Endpoint types | Required presence |
|---|---|---|---|
| `RecoMCTruthLink` | PFO to MC | `ReconstructedParticle` to `MCParticle` | yes |
| `MCTruthRecoLink` | MC to PFO | `MCParticle` to `ReconstructedParticle` | yes |
| `MarlinTrkTracksMCTruthLink` | track to MC | `Track` to `MCParticle` | yes |
| `MCTruthMarlinTrkTracksLink` | MC to track | `MCParticle` to `Track` | yes |
| `ClusterMCTruthLink` | cluster to MC | `Cluster` to `MCParticle` | yes |
| `MCTruthClusterLink` | MC to cluster | `MCParticle` to `Cluster` | yes |
| `CalohitMCTruthLink` | calorimeter hit to MC | `CalorimeterHit` to `MCParticle` | yes |

Presence is a file-level contract. A collection may validly contain zero
relations in an individual event. Additional producer collections are allowed.

Production validation must reject missing required collections, unresolved or
inconsistent endpoints, non-finite weights, inconsistent forward/inverse
pairs, and conflicting relation producers. It must record collection and
relation counts. The pinned launcher runs these EDM4hep checks on its REC
output. The structural manifest check described below has a smaller scope.

## Historical compatibility

`fcc_tau_workflow_product_manifest_v1` remains readable for frozen products.
A `fcc_tau_workflow_product_manifest_v2` manifest may describe suffixed relations only with
`profile: legacy_truthlink_v1`, `manifest_purpose: historical_compatibility`,
and `compatibility_mode: historical_read_only`. There is no implicit fallback
from missing `RecoMCTruthLink` to `RecoMCTruthLinkTruthlinkV1`, and historical
REC files are not renamed or rewritten.

## Validation

```bash
PYTHONPATH=src python scripts/validation/validate_contracts.py
PYTHONPATH=src python -m pytest -q tests/unit/test_product_manifest.py
```

With `--product-manifest FILE`, the static check also checks required
artifact paths, Parquet columns and the sample and source IDs stored in the
tables. It does not recompute the artifact hashes or inspect MC indices in
REC. The campaign publisher checks the stored hashes and verifies the
association inventory against REC. The TausFCCee Phase 2B collector checks
the receipt against the manifest, verifies the hashes of the REC, assignment
and source receipt files it reads, and checks event coverage, PFO keys and
ancestor targets during analysis. A quick look at a file or a change to an
observable does not require a separate production validation.
