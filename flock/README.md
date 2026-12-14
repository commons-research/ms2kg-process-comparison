# Isla Gabriola Flock

Run `make compare` from the comparison repository after provisioning both workflows. It runs the [native Mato job](job.toml) once in a fresh job directory using the same verified sample table and six raw spectra as ENPKG. Under `runs/run-*/flock/`, Mato writes the native graph to `flock/kg/graph-*.nq` and its report to `flock/reports/`.

## Workstation paths

| Variable | Default | Required contents |
| --- | --- | --- |
| `FLOCK_ROOT` | `flock/upstream/` in the comparison repository | Eight sibling source checkouts |
| `FLOCK_DATA_ROOT` | `/media/nvme8tb/isla-gabriola` | `hocofaisan/references/` and `mato/wikidata/` |
| `PATH_TO_SIRIUS` | the SIRIUS 6.5.4 executable of the [ENPKG installation](../legacy_enpkg/README.md) | SIRIUS for the SIRIUS branch, with `SIRIUS_USERNAME` and `SIRIUS_PASSWORD` from the environment or the ENPKG installation's `.env` |

Use absolute overrides for installations elsewhere. Outside the timer, preparation checks tracked source revisions and modifications, verifies the [reference, settings and snapshot digests](references.sha256) and builds locked release binaries. The job directory retains the source and digest manifests. The timed command includes Mato's own Cargo freshness checks and run report. Keep shared references and checkouts unchanged during the run.

## Cold setup

Use Linux with Rust supporting edition 2024, Cargo, a C toolchain, `pkg-config`, and the OpenSSL and SQLite development libraries. The [source manifest](sources.lock) lists all eight repository URLs and full revision hashes. From the comparison repository root, provision a fresh installation with the following commands.

```bash
(
  set -eu
  installed=${FLOCK_ROOT:-"$PWD/flock/upstream"}
  mkdir -p "$installed"
  while read -r species revision upstream; do
    git clone "$upstream" "$installed/$species"
    git -C "$installed/$species" checkout --detach "$revision"
  done < flock/sources.lock
)
```

Under `$FLOCK_DATA_ROOT/hocofaisan/references/`, stage the [ISDB positive-mode library](https://zenodo.org/records/14887271/files/isdb_lotus_pos_energySum.mgf?download=1) as `isdb_lotus_pos_energySum.mgf` and decompress the [LOTUS metadata](https://zenodo.org/records/7534071/files/230106_frozen_metadata.csv.gz?download=1) to `230106_frozen_metadata.csv`. The job checks both uncompressed files and the matcher settings against the SHA-256 digests recorded by Hocofaisan for the toy annotation.

Under `$FLOCK_DATA_ROOT/mato/wikidata/`, stage the complete `taxa.sqlite` and `chemicals.sqlite` files identified in the [digest manifest](references.sha256). These snapshots are not bundled here. Cunaguaro's `taxon-index` and `chemical-index` commands query live Wikidata, so newly generated indexes cannot be assumed to match these files. `make compare` requires the exact snapshot bytes.

## Graph scope and checks

Mato validates and ingests the dataset, enriches taxa, processes both polarities with Picoto `jobs = 2`, registers outputs, annotates eligible spectra, enriches chemicals and exports N-Quads. The job uses dataset concept DOI `10.5281/zenodo.10018264` and disables index creation and partial graph export. [Hocofaisan](https://github.com/oolonek/hocofaisan/blob/1cdf95c05ba9ca419555701de09bde46a040ba81/src/main.rs) skips blanks, quality controls and negative mode. Only the positive-mode biological sample qualifies for annotation.

The [Mato runner](https://github.com/oolonek/mato/blob/436e5f11eea2754b6e9743e5389e0e1f2d1201cc/src/main.rs) requires populated index snapshots and the three Picoto output files for each raw spectrum. A failed annotation can leave saved hits available to chemical enrichment, but this profile suppresses partial graph export. After native export, the comparison runner writes `reconciled.ttl` in the Flock trial directory and validates it against the common [shapes](../schema/shapes-v3.ttl) outside the timer.

## SIRIUS branch

Published Flock does not run SIRIUS. The benchmark adds a branch inside Flock's timed command, after Mato. [`sirius.py`](sirius.py) runs SIRIUS 6.5.4 with ENPKG's settings on Picoto's paired `_sirius.mgf` of each biological sample in positive mode and writes all candidates. Where Picoto labels a feature's ion form from a co-eluting partner ion, its `ION=` field restricts SIRIUS to that form. Other features keep ENPKG's fallback adducts. Spectral-matcher's `import-sirius` and `rank-sirius` then reorder them with the frozen LOTUS occurrences of the sample taxon. The Flock adapter keeps the top candidate of each feature twice, in native order as `SIRIUS CSI:FingerID` and in LOTUS order as `SIRIUS CSI:FingerID reordered by LOTUS occurrences`. Its Wikidata links are every item of Mato's chemical snapshot that shares the connectivity block. The LOTUS order promotes candidates that LOTUS records in related taxa, so agreement with LOTUS rises partly by construction.
