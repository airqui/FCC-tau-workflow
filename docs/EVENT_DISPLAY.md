# Inspect ILD events with GLCED

Use the official k4MarlinWrapper example installed by Key4hep. It reads
EDM4hep through the wrapper's I/O and conversion layer, loads the DD4hep
compact, and sends the event to `glced` through `DDCEDViewer`.
Historical display audit (`/lhome/ific/a/airqui/FCC/archive/TausFCCee_pre_consolidation_active_20260902/docs/EVENT_DISPLAY_AUDIT_20260821.md#comparison-with-glced--k4marlinwrapper`)

## Open a validated REC file

Use an IFIC graphical session or connect from a machine with a local X
server. Start the viewer and reader on the same IFIC host.

```bash
ssh -Y glui02
```

The example below uses a REC file from the validated PYTHIA8 10k campaign.
Its manifest records the November 26 Key4hep `Thu` build and
`ILD_FCCee_v01`. For a different REC file, use its recorded environment
and compact. Weekday views rotate. Check the setup and externals hashes
against the campaign provenance before relying on the recorded build. If
it has rotated out, check a compatible nightly with the REC and its
geometry before displaying events. [Software updates](SOFTWARE_UPDATES.md)

```bash
source /cvmfs/sft-nightlies.cern.ch/lcg/views/devkey-head/Thu/x86_64-el9-gcc16-opt/setup.sh
test -n "${DISPLAY:-}"
command -v glced k4run
test -r "$K4MARLINWRAPPER/examples/event_display.py"

export COMPACT="$k4geo_DIR/FCCee/ILD_FCCee/compact/ILD_FCCee_v01/ILD_FCCee_v01.xml"
rec=/lhome/ific/a/airqui/FCC/pythia8_pr209_10k_psbc35/910000000/outputs/out_0/out_0_REC.edm4hep.root
printf '%s  %s\n' 6971c7db932873bf1051a9d250acf06a48ba1952b1f22c157f517719d39d694e "$COMPACT" |
  sha256sum -c
```

Once the checks pass, start GLCED. Wait for its window, then run the
official example. The two-event limit is useful for a first exercise.

```bash
glced &
ced_pid=$!

k4run "$K4MARLINWRAPPER/examples/event_display.py" \
  --inputFiles="$rec" --compactFile="$COMPACT" --num-events=2
```

Rotate or zoom the detector and use the **Layers** menu to inspect hits,
tracks, clusters and PFOs. Press Enter in the terminal running `k4run`
when `DDCEDViewer` prompts for a key to advance to the next event. Stop the
reader with Ctrl-C if needed, then close the viewer window or run
`kill "$ced_pid"` to stop the viewer you started.

## Troubleshoot

- If the window fails to open, check `DISPLAY`, the local X server and
  OpenGL support over X11 forwarding. An IFIC graphical session is another
  option.
- If only some layers appear, check which collections the event contains
  with `podio-dump -e 0 "$rec"`. The official example configures
  `MarlinTrkTracks`, `PandoraClusters`, `PandoraPFOs` and several hit
  collections. Available layers depend on the file and the example's
  collection list.
- If the geometry fails to load, compare the compact checksum with the REC
  manifest and verify that the matching Key4hep environment is loaded.
- To check the command without opening a viewer, append `--dry-run` to the
  `k4run` command. Both the November 26 `Thu` and November 30 `Mon` views
  provided `glced` and the official example at the path above, and both
  passed that CLI check with the reference REC. Interactive rendering and
  event stepping still need an X11 test.
