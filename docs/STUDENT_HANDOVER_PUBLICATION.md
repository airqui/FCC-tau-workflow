# Published student handover record

This page records the baseline of the independent student trial on
30 November 2026. Use the [Student HOW-TO](STUDENT_HOWTO.md) for current
instructions.

| Repository | Published branch | Trial commit |
| --- | --- | --- |
| FCC-tau-workflow | `integration/fcc-tau-benchmark-handover` | `9fec974` |
| TausFCCee | `integration/fcc-tau-benchmark-handover` | `b6741a7` |

The published workflow included the official ILD campaign profile, Condor
worker, extraction tools and publisher for reconstruction and association
data. The analysis repository included the raw tau-spin benchmark and Phase
2B_v4 catalogue. The trial ran a three-event SIM/REC chain, extracted
direct and ancestor associations, and published and read the results.
It also reproduced 206 historical analysis artifacts byte for byte,
exercised the three generator readers and modified a plotting observable.

The trial recorded conditional acceptance. GLCED needed a graphical session,
and the mediated environment limited Condor network-interface discovery.
The student guide records the IFIC prerequisites for each. Existing release
notes and production manifests remain the record of the software that
generated each dataset.

Shared ILDConfig, CVMFS software, raw inputs, spin summary inputs and
production data stay outside Git. The GLCED exercise uses the official
k4MarlinWrapper example supplied by Key4hep. The untracked
`TausFCCee/EventDisplay/ced_edm4hep.py` remains outside the handover.
