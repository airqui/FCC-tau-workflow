#!/usr/bin/env bash
# Run one pinned source. V2 aggregation is performed separately.
set -eo pipefail
if [[ $# != 4 && $# != 5 ]] || [[ $# == 5 && "$5" != --check-only ]]; then
    echo "Usage: $0 CAMPAIGN_YAML KEY4HEP_SETUP PRODUCTION_ROOT SOURCE_ID [--check-only]" >&2
    exit 2
fi
profile=$1
setup=$2
export FCC_TAU_PRODUCTION=$3
source_id=$4
[[ "$profile" = /* && "$setup" = /* && "$FCC_TAU_PRODUCTION" = /* ]] || {
    echo "Campaign, setup and production paths must be absolute" >&2; exit 2;
}
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$repo"
[[ -r "$profile" && -r "$setup" && -d "$FCC_TAU_PRODUCTION" && -w "$FCC_TAU_PRODUCTION" ]] || {
    echo "Worker requires a readable campaign and CVMFS setup, and a writable shared production root" >&2; exit 2;
}
source "$setup"
export PYTHONPATH="$repo/src:$repo${PYTHONPATH:+:$PYTHONPATH}" PYTHONDONTWRITEBYTECODE=1
export OMP_NUM_THREADS=1 OMP_THREAD_LIMIT=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 ROOT_MAX_THREADS=1 PYTHON_CPU_COUNT=1 TBB_NUM_THREADS=1
set -u
out=$(python -B - "$profile" "$setup" "$source_id" <<'PY'
from pathlib import Path
import sys
from scripts.workflow.run_pinned_campaign import load_campaign_config, output_directory

config, setup = (Path(value).resolve() for value in sys.argv[1:3])
profile = load_campaign_config(config)
if (config.parent / profile["software"]["key4hep_setup"]).resolve() != setup:
    raise SystemExit("Worker setup path does not match the campaign configuration")
print(output_directory(profile, sys.argv[3]))
PY
)
launcher=(python -B scripts/workflow/run_pinned_campaign.py "$profile" --source-id "$source_id")
if [[ ${5:-} == --check-only ]]; then
    exec "${launcher[@]}"
fi
"${launcher[@]}" --run

fields=$(python -B - "$out/rec_relations.json" "$source_id" <<'PY'
from pathlib import Path
import json
import sys
from scripts.workflow.run_pinned_campaign import check_hash

receipt = json.loads(Path(sys.argv[1]).read_text())
events = receipt["events"]
if (receipt["status"] != "PASS" or receipt["source_file_id"] != sys.argv[2]
        or len(events) != receipt["requested_events"]):
    raise SystemExit("REC validation receipt does not match the requested source and event count")
rec = receipt["rec"]
check_hash(Path(rec["path"]), rec["sha256"])
print(receipt["sample"], rec["path"], len(events), sep="\n")
PY
)
mapfile -t values <<< "$fields"
sample=${values[0]}
rec=${values[1]}
events=${values[2]}
direct="$out/L_direct"
ancestor="$out/L_ancestor"
mkdir "$direct" "$ancestor"
set -o noclobber
python -B scripts/workflow/extract_truthlink_assignments.py --source-rec "$rec" --linked-rec "$rec" \
    --source-file-id "$source_id" --relation-collection RecoMCTruthLink --expected-events "$events" \
    --assignment-output "$direct/assignments.parquet" --candidate-output "$direct/candidates.parquet" \
    --summary-output "$direct/extraction_summary.json" --checksum-linked-rec \
    > "$direct/extraction.log" 2>&1 || { rc=$?; echo "L_direct failed; see $direct/extraction.log" >&2; exit "$rc"; }
python -B scripts/workflow/extract_lancestor_assignments.py --source-rec "$rec" --sample "$sample" \
    --source-file-id "$source_id" --expected-events "$events" --direct-assignment "$direct/assignments.parquet" \
    --ancestor-output "$ancestor/assignments.parquet" --summary-output "$ancestor/summary.json" \
    > "$ancestor/extraction.log" 2>&1 || { rc=$?; echo "L_ancestor failed; see $ancestor/extraction.log" >&2; exit "$rc"; }
printf 'PASS: %s/%s with %s validated events\n' "$sample" "$source_id" "$events"
