# Updating the FCC-tau software at IFIC

Qualify an update with a new campaign profile and fresh Lustre output. Keep
the pins, checkouts, and provenance of active and historical campaigns.

## 1. Inspect the available nightlies

```bash
views=/cvmfs/sft-nightlies.cern.ch/lcg/views/devkey-head
platform=x86_64-el9-gcc16-opt
for day in Mon Tue Wed Thu Fri Sat Sun; do
  setup="$views/$day/$platform/setup.sh"
  if test -r "$setup"; then stat -c '%y %n' "$setup"; fi
done
```

The newest setup timestamp identifies a candidate. Confirm the matching
externals manifest, required packages and their builds before selecting it.
For example, inspect the currently recorded Monday path with:

```bash
day=Mon
setup="$views/$day/$platform/setup.sh"
externals="/cvmfs/sft-nightlies.cern.ch/lcg/nightlies/devkey-head/$day/LCG_externals_$platform.txt"
sha256sum "$setup" "$externals"
while IFS=';' read -r package tag version prefix rest; do
  package=$(xargs <<< "$package")
  prefix=$(xargs <<< "$prefix")
  case "$package" in
    clupatra|conformaltracking|k4rectracker|marlinreco|ddmarlinpandora|k4geo|EDM4hep|Gaudi|DD4hep|k4fwcore|k4marlinwrapper|podio)
      printf '%s ' "$package"
      sed -nE 's/.*REVISION:[[:space:]]*([^,[:space:]]+).*/\1/p' \
        "$prefix/.buildinfo_${package}.txt"
      ;;
  esac
done < "$externals"
```

Record the build date, architecture, setup and externals hashes,
and installed revisions. When CVMFS reports a short revision, resolve it
against the official upstream repository and record the full commit and
its source. Check that the candidate supplies the components required
by the chosen ILDConfig, including official TrackMerger, Pandora and
RecoMCTruthLinker. A weekday path can change between jobs.

## 2. Pin a separate official ILDConfig checkout

Fetch the official source into a new student-owned checkout under
`fcc-tau-dependencies`. Substitute your verified official commit for the
example hash when qualifying a future update.

```bash
deps="$workspace/fcc-tau-dependencies"
commit=a6f8532be7b7283692bf48601c21b015d65ebe1b
mkdir -p "$deps"
checkout="$deps/ILDConfig_official_${commit:0:7}"
git clone https://github.com/iLCSoft/ILDConfig.git "$checkout"
git -C "$checkout" switch --detach "$commit"
git -C "$checkout" rev-parse HEAD
git -C "$checkout" status --short
```

With an existing official clone that contains the commit, use
`git -C "$official_clone" worktree add --detach "$checkout" "$commit"`
instead. Either way, expect a clean checkout. Keep active shared worktrees
on their pinned commits.

## 3. Qualify the new profile

Copy a [working profile](STUDENT_HOWTO.md#6-configure-a-student-campaign-on-lustre)
and update its `software` pins and ILDConfig path. Record the chosen compact
model, path, hash and k4geo revision together. Use a new campaign ID in both
the profile and its input manifest. Choose an unused Lustre output root.

```bash
# Set profile to the new YAML, source_id to an input manifest ID,
# and FCC_TAU_PRODUCTION to the fresh student Lustre root.
cd "$workflow"
source "$setup"
export PYTHONPATH="$workflow/src${PYTHONPATH:+:$PYTHONPATH}"
command -v ddsim k4run
# For the ILD_FCCee_v01 example, compare with detector.compact_sha256.
sha256sum "$K4GEO/FCCee/ILD_FCCee/compact/ILD_FCCee_v01/ILD_FCCee_v01.xml"
python -B scripts/workflow/run_pinned_campaign.py "$profile" --source-id "$source_id"
```

This launcher's preflight checks the pins and input without processing
events. When qualifying a new stack for production, follow with one small
authorized SIM/REC run in a fresh root and review its canonical REC receipt
and assignment outputs before scaling. A mismatch blocks the new profile.
Preserve the previous campaign and its records.

A dated stable Key4hep release can be a candidate when its platform and
installed components meet the same checks. Qualify it separately. The
current pinned launcher reads LCG externals metadata. A stable distribution
with different metadata needs an explicit provenance and validation path
before using this launcher for that release.
