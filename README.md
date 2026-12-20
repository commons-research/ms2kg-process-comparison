# Comparing MS-to-KG pipelines

[![Offline checks](https://github.com/commons-research/ms2kg-process-comparison/actions/workflows/offline-checks.yml/badge.svg)](https://github.com/commons-research/ms2kg-process-comparison/actions/workflows/offline-checks.yml)

**[Results of the latest trial](https://commons-research.github.io/ms2kg-process-comparison/) · [Common schema](schema/shapes-v3.ttl) · [Terms and validation guide](schema/README.md) · [Taxon–chemical pair query](rdf/taxon-chemical-pairs.rq)**

This repository compares two extract, transform and load (ETL) pipelines that turn raw LC-MS/MS data of natural extracts into a knowledge graph: [ENPKG](https://github.com/enpkg/enpkg_full) with MZmine, and the [Isla Gabriola Flock](https://github.com/oolonek/isla-gabriola-flock). Both process the same six raw acquisitions and sample metadata of [ENPKG toy dataset 0.2](https://doi.org/10.5281/zenodo.10018590). Each trial asks four questions of each pipeline.

1. What does a run cost in wall time and peak memory?
2. How large is its native graph, and how much of it survives in the shared schema?
3. Which pairs of a sample taxon and a Wikidata chemical do both pipelines propose, and which only one?
4. How many of those pairs does [LOTUS](https://doi.org/10.5281/zenodo.7534071) already record for the sample's species?

Two adapters map each pipeline's native graph into one schema that names things with Wikidata and links them with [SOSA](https://www.w3.org/TR/vocab-ssn/), so the answers come from the same queries on both graphs. The [results page](https://commons-research.github.io/ms2kg-process-comparison/) shows them for the latest trial and opens both graphs in the browser.

## The two pipelines

The Flock is a set of small Rust programs, one per task, coordinated by Mato. Its authors also maintain this comparison. The table pairs each step with the program that does it in each pipeline.

| Step | ENPKG | Flock |
|---|---|---|
| Run the steps in order | [workflow scripts](https://github.com/enpkg/enpkg_full/tree/61986cdc8be7fcc6a20489db1a34c55b0357096e/workflow) | [Mato](https://github.com/oolonek/mato) |
| Check raw files and record sample metadata | `01_enpkg_data_organization` | [Machaca](https://github.com/oolonek/machaca) and [Peregrino](https://github.com/oolonek/peregrino) |
| Detect features and export MS2 spectra | [MZmine](legacy_enpkg/MZMINE.md) 4.11 | [Picoto](https://github.com/oolonek/picoto), which also labels ion forms |
| Resolve the sample taxon | `02_enpkg_taxo_enhancer` | [Cunaguaro](https://github.com/oolonek/cunaguaro) |
| Match spectra to ISDB with taxonomic reweighting | `03_enpkg_mn_isdb_isdb_taxo`, plus matches by mass alone | [Hocofaisan](https://github.com/oolonek/hocofaisan) with [spectral-matcher](https://github.com/earth-metabolome-initiative/spectral-matcher) |
| Propose structures with SIRIUS CSI:FingerID | `04_enpkg_sirius_canopus` | the [SIRIUS branch](flock/README.md#sirius-branch) this comparison adds, then spectral-matcher's LOTUS reordering |
| Link chemicals to Wikidata | `05_enpkg_meta_analysis`, with live Wikidata queries | Cunaguaro, with Wikidata indexes rebuilt each trial |
| Export the graph | `06_enpkg_graph_builder`, Turtle | Mato, N-Quads |

The Flock's dataset downloader, [Sapayoa](https://github.com/oolonek/sapayoa), is pinned but unused, because the comparison supplies the verified input files itself.

## Keeping the comparison fair

- **Same input.** Both pipelines read the same six raw files and metadata table. Their SHA-256 digests are checked before and after each pipeline runs.
- **Same references.** Both use ISDB ([10.5281/zenodo.14887271](https://doi.org/10.5281/zenodo.14887271)) and the LOTUS dataset frozen on 2023-01-06.
- **Same SIRIUS settings.** The Flock SIRIUS branch runs SIRIUS 6.5.4 with ENPKG's settings. The spectra still differ, since each pipeline detects its own features. Picoto also labels a feature's ion form when a co-eluting partner ion supports it, and SIRIUS then considers that form only. ENPKG's MZmine export carries no ion forms, so SIRIUS tries its fallback adducts on every ENPKG feature.
- **Rank 1 only.** Every pair count uses each method's rank-1 candidates, ties included. ENPKG reports rank 1 only, while Hocofaisan reports up to 20 ranks, which stay in the graph.
- **One linking rule.** Every candidate links to every Wikidata item that shares its InChIKey connectivity block, the first 14 letters, because no method here distinguishes stereoisomers.
- **Methods kept apart.** ENPKG's matches by mass alone are kept only when LOTUS records the structure in the sample's species, so they agree with LOTUS by construction. They form their own method. The Flock's LOTUS-ordered SIRIUS favours structures LOTUS records in related taxa, so part of its LOTUS agreement is by construction too.
- **Timing.** Each trial measures each pipeline once, on a shared machine. The results record its CPU, memory and load average. ENPKG's live web queries run inside its timer. The Flock rebuilds its Wikidata indexes in its untimed preparation, and that rebuild is reported in its own column. With `SIRIUS_FROM`, ENPKG's time excludes SIRIUS.
- **Wikidata moves.** ENPKG queries Wikidata live and the Flock rebuilds its indexes from Wikidata in every trial, so trials on different days can link different items.

## Requirements

- Linux with GNU Make, GNU `time`, `curl`, `uv`, Python 3.11 or later, Docker for publishing, and the [Rust toolchain the Flock needs](flock/README.md#cold-setup).
- About 130 GiB of memory, the peak SIRIUS reached in every trial. The two pipelines run one after the other.
- A [MZmine licence](legacy_enpkg/MZMINE.md) on an mzio account and a [SIRIUS account](legacy_enpkg/README.md#one-time-setup).
- Network access to Zenodo for the input and references, to the [QLever Wikidata endpoint](https://qlever.dev/wikidata), and to the web services ENPKG calls.
- About 40 minutes per trial when ENPKG reruns SIRIUS, including about 10 minutes of Flock index rebuilding.

## Run from scratch

Provision [ENPKG with MZmine and SIRIUS](legacy_enpkg/README.md) and [the Flock](flock/README.md). From the repository root run:

```bash
make compare
```

Each invocation creates a private `runs/run-*/` directory and runs each pipeline **once**. No previous trial is overwritten. ENPKG uses [`for-benchmark` at `61986cdc8b`](https://github.com/enpkg/enpkg_full/tree/61986cdc8be7fcc6a20489db1a34c55b0357096e). The Flock uses the [pinned source revisions](flock/sources.lock) and [Mato job](flock/job.toml).

ENPKG reruns SIRIUS by default. `make compare SIRIUS_FROM=runs/run-…` copies that earlier run's SIRIUS outputs instead, and stops unless the SIRIUS input spectra of both trials are byte-identical.

| Inside the printed run directory | What to inspect |
|---|---|
| `comparison.tsv` | Wall seconds and peak resident memory in KiB for native ETL and reconciliation separately, distinct triple counts for each graph, any stage copied from an earlier run, the one-minute load average when each pipeline started, and the Flock's untimed index rebuild in seconds |
| `host.tsv` | CPU model, logical CPUs and memory of the machine |
| `flock/index-build.tsv` | Build seconds, SHA-256 and fetch time of each Flock Wikidata index |
| `enpkg/native.sha256`, `flock/native.sha256` | Relative filenames and checksums of the original Turtle or N-Quads exports under each pipeline directory |
| `enpkg/reconciled.ttl`, `flock/reconciled.ttl` | Each pipeline's annotations expressed under the common schema |
| `pair-summary.md`, `pair-evidence.tsv` | Shared and exclusive Wikidata taxon–chemical pairs, including annotation method and key agreement |

Native counts take the union across documents and named graphs. Reconciliation represents the evidence covered by the common schema, so its triple count can be larger or smaller than the native count. The timers exclude setup, counting, SHACL validation and comparison. A proposed chemical is a candidate, and no trial confirms that it occurs in the sample.

## Publish a trial

`make viewer RUN=runs/run-…` writes the run's shared-schema graphs as a [rete](https://caviri.github.io/rete/) file under `site/`, one named graph per pipeline, packs each pipeline's native graph files with their checksum manifest, rewrites the results page and removes the previous trial's files. Pushing `site/` to `main` deploys it to GitHub Pages. The published files are released under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), since they derive from the toy dataset, ISDB and LOTUS, all CC BY 4.0, and from Wikidata, CC0 1.0.

[Change the schema or an adapter](CONTRIBUTING.md). `make check` runs the offline tests that the badge above reports. Keep raw logs, credentials and measurements out of Git. Only the files of a published trial enter Git, under `site/`.

## Licence

The code is released under the [MIT License](LICENSE). The published trial files under `site/` are released under CC BY 4.0, as described above.
