# Shared RDF application profile, version 3

The tracked [`shapes-v3.ttl`](shapes-v3.ttl) is the common contract for both workflows. Its [W3C SHACL](https://www.w3.org/TR/shacl/) constraints describe what every `reconciled.ttl` must express. The shapes have local names. Trial data use existing terms only.

## Design rule

Wikidata supplies the things and their identifiers. [SOSA](https://www.w3.org/TR/2017/REC-vocab-ssn-20171019/) supplies the links between a sample, an observation and its result. Another vocabulary is used only where neither has a term.

```mermaid
flowchart LR
  S[Sample] -- "sosa:isSampleOf" --> T[Wikidata taxon]
  Q[Acquisition] -- "sosa:hasFeatureOfInterest" --> S
  Q -- "sosa:hasResult" --> F[Raw data file]
  X[Feature] -- "wdt:P144" --> F
  A[Annotation] -- "sosa:hasFeatureOfInterest" --> X
  A -- "sosa:hasResult" --> C[Candidate structure]
  C -- "rdfs:seeAlso" --> W[Wikidata chemical]
```

Acquisitions and annotations are both `sosa:Observation`. Their `sosa:observedProperty` tells them apart. An acquisition observes a [mass spectrum](https://www.wikidata.org/wiki/Q2360668) of a sample. An annotation observes the [chemical structure](https://www.wikidata.org/wiki/Q500256) behind a feature.

## Terms

| Fact | Term | Source |
|---|---|---|
| A material is a sample | `wdt:P31` [`wd:Q485146`](https://www.wikidata.org/wiki/Q485146) | Wikidata |
| Sample identifier | [`wdt:P217`](https://www.wikidata.org/wiki/Property:P217) inventory number | Wikidata |
| Role `sample`, `qc` or `blank` | `dcterms:type` | Dublin Core. Wikidata has no item for a blank or a QC sample. |
| Biological sample represents a taxon | `a sosa:Sample`, [`sosa:isSampleOf`](https://www.w3.org/TR/2017/REC-vocab-ssn-20171019/#SOSAisSampleOf) a Wikidata taxon | SOSA |
| Taxon name as reported | `dwc:verbatimIdentification` | Darwin Core. Kept when resolution to Wikidata fails. |
| Acquisition of a sample | `a sosa:Observation`, `sosa:hasFeatureOfInterest`, `sosa:observedProperty wd:Q2360668` | SOSA |
| Technique | `sosa:usedProcedure` [`wd:Q873864`](https://www.wikidata.org/wiki/Q873864) (LC-MS) | SOSA, Wikidata |
| Polarity | [`wdt:P1552`](https://www.wikidata.org/wiki/Property:P1552) with PSI-MS [positive](http://purl.obolibrary.org/obo/MS_1000130) or [negative](http://purl.obolibrary.org/obo/MS_1000129) scan | Wikidata property, PSI-MS value. Wikidata has no polarity item. |
| Raw data file | `sosa:hasResult`, `wdt:P31` [`wd:Q2110223`](https://www.wikidata.org/wiki/Q2110223), `rdfs:label` file name | SOSA, Wikidata |
| File checksum | [`wdt:P4092`](https://www.wikidata.org/wiki/Property:P4092), a SHA-256 digest in 64 hexadecimal characters | Wikidata |
| Feature comes from a raw file | [`wdt:P144`](https://www.wikidata.org/wiki/Property:P144) based on, with the producer's feature number in `dcterms:identifier` | Wikidata |
| Annotation of a feature | `a sosa:Observation`, `sosa:hasFeatureOfInterest`, `sosa:observedProperty wd:Q500256` | SOSA |
| Annotation software | [`sosa:madeBySensor`](https://www.w3.org/TR/2017/REC-vocab-ssn-20171019/#SOSAmadeBySensor), for example [SIRIUS](https://www.wikidata.org/wiki/Q124358188) | SOSA, which counts software as a sensor |
| Annotation method | `sosa:usedProcedure`, the IRI of the method's documentation | SOSA |
| Rank of the candidate | [`wdt:P1352`](https://www.wikidata.org/wiki/Property:P1352) ranking | Wikidata |
| Score and adduct as reported | `sio:SIO_000008` to a `schema:PropertyValue` holding the native field name and value | SIO, schema.org. Wikidata has no property for either. |
| Candidate structure | `sosa:hasResult` | SOSA |
| Annotation identifier, and the library evidence identifier where the tool reports one | `dcterms:identifier`, `dcterms:source` on the annotation. An ENPKG identifier names the report, feature, rank and connectivity block, as in `structure_identifications.tsv#440/1/DNVPQKQSNYMLRS`, so it does not depend on row order. | Dublin Core |
| InChI, full InChIKey and formula of the candidate | `wdt:P234`, `wdt:P235`, `wdt:P274` | Wikidata |
| SMILES documented as two-dimensional | [`wdt:P233`](https://www.wikidata.org/wiki/Property:P233), the string as reported | Wikidata. Today only the ISDB column `structure_smiles_2D`. |
| SMILES of undocumented flavour | `schema:smiles` | schema.org |
| 14-letter InChIKey connectivity block | `schema:identifier` to a `schema:PropertyValue` named `InChIKey connectivity block` | schema.org. A short block cannot satisfy `wdt:P235`. |
| Wikidata chemical matched to a candidate | `rdfs:seeAlso` every Wikidata item sharing the candidate's connectivity block in the pipeline's chemical reference, with the match origin in `dcterms:source`. Neither spectral matching nor SIRIUS resolves stereoisomers. | RDFS |
| Key, isomeric SMILES, PubChem CID and label of that chemical | `wdt:P235`, `wdt:P2017`, `wdt:P662`, `rdfs:label` on the Wikidata item itself. A candidate carries no PubChem list of its own. | Wikidata |

No graph states that a chemical is found in a taxon. A candidate annotation does not establish that. The comparison derives candidate pairs by following the links above.

Agreement between a candidate and a matched item is computed from their keys. Identical complete InChIKeys give `full-key`. A shared first block alone gives `connectivity-only`. Anything else stays `unverified`. An item may carry several keys when sources disagree, and the strongest agreement counts. No `owl:sameAs` is asserted.

## Identifiers

Every node is an IRI, and the shapes refuse blank nodes for observations, features, candidates and property values. An IRI is built from what identifies the thing in the native output, so the same evidence gets the same IRI in every trial. The benchmark's IRIs start with `https://github.com/commons-research/ms2kg-process-comparison#10018590/`, the Zenodo record of the input. Each part is percent-encoded.

| Node | IRI after that prefix | Example |
|---|---|---|
| Sample | `sample/<sample ID>` | `sample/VGF151_E05` |
| Acquisition | `acquisition/<raw file>` | `acquisition/VGF151_E05_pos.mzXML` |
| Raw data file | `file/<raw file>` | `file/VGF151_E05_pos.mzXML` |
| Feature | `feature/<pipeline>/<raw file>/<feature number>` | `feature/enpkg/VGF151_E05_pos.mzXML/440` |
| Annotation | `<feature>/annotation/<method>/<annotation identifier>` | `…/440/annotation/sirius/structure_identifications.tsv%23440%2F1%2FDNVPQKQSNYMLRS` |
| Candidate | `<annotation>/candidate` | |
| Score or adduct | `<annotation>/<native field name>` | `…/annotation/sirius/…/CSI%3AFingerIDScore` |
| Connectivity block | `inchikey-block/<block>`, shared by every candidate and Wikidata item with that block | `inchikey-block/DNVPQKQSNYMLRS` |

The pipeline is part of a feature IRI because feature numbers belong to each workflow. Feature 440 of ENPKG and feature 440 of Flock are different signals.

## Maintain the contract

Edit [`shapes-v3.ttl`](shapes-v3.ttl) when intentionally changing what a conforming graph may or must express. Exercise the constraint on a conforming and a violating example in [`test_shacl.py`](../test_shacl.py). Apply the same contract to both workflows.

The tracked [`fixtures/toy-v3.ttl`](../fixtures/toy-v3.ttl) records the expected sample and acquisition facts for the toy dataset. Edit it when those facts change and check both adapters against it. Chemical candidates differ between workflows and do not belong in that fixture.

The [ENPKG adapter](../legacy_enpkg/chemicals.py) reads the final SIRIUS report, the reweighted ISDB report and the native structure database. ISDB rows that ENPKG marks `MS1_match`, a match by mass alone kept only when LOTUS reports the structure in the sample's species, become their own method. The [Flock adapter](../flock/chemicals.py) reads Hocofaisan's saved spectral hits, Mato's chemical index and the LOTUS structures Hocofaisan matched, then the top candidate of each feature from the [Flock SIRIUS branch](../flock/README.md#sirius-branch) in native and in LOTUS order. Both link a candidate to every Wikidata item that shares its connectivity block. Both keep tied and unresolved candidates. A score belongs to its method and is not comparable across methods. The same feature number can denote different signals in different acquisitions or workflows.

## Validate a graph offline

Install the [Python dependencies](../requirements.txt) and run the validator from the repository root. Plain and gzip-compressed Turtle are supported.

```sh
workspace=/path/to/completed/workspace
python schema/validate.py "$workspace/enpkg/reconciled.ttl" "$workspace/flock/reconciled.ttl"
```

The validator reads local files without credentials or online lookups. A violation produces a SHACL report naming the offending node and a nonzero exit status. A conforming trial may have no chemical hits or no resolved taxon, so it can yield zero [taxon and chemical pairs](../rdf/README.md).

## Query one export

The [sample-to-candidate query](candidates-by-sample.rq) counts annotations by sample, software and method.

```sh
python - "$workspace/enpkg/reconciled.ttl" <<'PY'
import sys
from pathlib import Path
from rdflib import Graph

graph = Graph().parse(Path(sys.argv[1]), format='turtle')
query = Path('schema/candidates-by-sample.rq').read_text()
for sample, software, procedure, count in graph.query(query):
    print(sample, software, procedure, count, sep='\t')
PY
```

To check the contract and both adapters against local examples, run `make check` from the repository root.
