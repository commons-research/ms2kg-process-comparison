"""Reconcile a trial's native sample, acquisition and chemical evidence."""

import argparse
import csv
from pathlib import Path
from urllib.parse import quote

from rdflib import Graph, Literal, Namespace, RDF, RDFS
from rdflib.namespace import DCTERMS, SOSA

from benchmark_input import INPUT_DIGESTS
from chemical_schema import DIRECT, export_chemicals
from flock.shared import read_samples as read_flock
from legacy_enpkg.shared import read_samples as read_enpkg
from shared_terms import DATA, FILES, WIKIDATA, write_turtle


SAMPLES = Namespace(DATA + 'sample/')
ACQUISITIONS = Namespace(DATA + 'acquisition/')
DWC = Namespace('http://rs.tdwg.org/dwc/terms/')
OBO = Namespace('http://purl.obolibrary.org/obo/')
POLARITY = {'pos': OBO.MS_1000130, 'neg': OBO.MS_1000129}
READERS = {'enpkg': read_enpkg, 'flock': read_flock}


def export_trial(pipeline, trial, metadata):
    """Build a graph from native evidence, using the verified source table to check coverage."""
    with metadata.open(encoding='utf-8', newline='') as stream:
        expected = {row['sample_id']: row for row in csv.DictReader(stream, delimiter='\t')}
    graph = Graph()
    for prefix, namespace in (
        ('sample', SAMPLES), ('run', ACQUISITIONS), ('file', FILES),
        ('wd', WIKIDATA), ('wdt', DIRECT), ('obo', OBO), ('dwc', DWC),
    ):
        graph.bind(prefix, namespace)
    for identifier, role, name, taxon, acquisitions in READERS[pipeline](trial):
        row = expected.pop(identifier, None)
        if row is None or (role, name) != (row['sample_type'], row['source_taxon']):
            raise ValueError(f'{pipeline}: unexpected or conflicting sample {identifier!r}')
        if sorted(acquisitions) != sorted((polarity, row[f'sample_filename_{polarity}']) for polarity in POLARITY):
            raise ValueError(f'{pipeline}: acquisition evidence differs from the input for {identifier}')
        sample = SAMPLES[quote(identifier, safe='')]
        graph.add((sample, DIRECT.P31, WIKIDATA.Q485146))
        graph.add((sample, DIRECT.P217, Literal(identifier)))
        graph.add((sample, DCTERMS.type, Literal(role)))
        if role == 'sample':
            graph.add((sample, RDF.type, SOSA.Sample))
        if name:
            graph.add((sample, DWC.verbatimIdentification, Literal(name)))
            if taxon:
                graph.add((sample, SOSA.isSampleOf, WIKIDATA[taxon]))
        for polarity, filename in acquisitions:
            key = quote(filename, safe='')
            acquisition = ACQUISITIONS[key]
            artifact = FILES[key]
            graph.add((acquisition, RDF.type, SOSA.Observation))
            graph.add((acquisition, SOSA.hasFeatureOfInterest, sample))
            graph.add((acquisition, SOSA.observedProperty, WIKIDATA.Q2360668))
            graph.add((acquisition, SOSA.usedProcedure, WIKIDATA.Q873864))
            graph.add((acquisition, DIRECT.P1552, POLARITY[polarity]))
            graph.add((acquisition, SOSA.hasResult, artifact))
            graph.add((artifact, DIRECT.P31, WIKIDATA.Q2110223))
            graph.add((artifact, RDFS.label, Literal(filename)))
            graph.add((artifact, DIRECT.P4092, Literal(INPUT_DIGESTS[f'msdata/raw/{filename}'])))
    if expected:
        raise ValueError(f'{pipeline}: missing sample records: {sorted(expected)}')
    return graph


def reconcile(pipeline, trial, metadata):
    graph = export_trial(pipeline, trial, metadata)
    graph += export_chemicals(pipeline, trial)
    write_turtle(graph, trial / 'reconciled.ttl')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pipeline', choices=READERS)
    parser.add_argument('trial', type=Path)
    parser.add_argument('metadata', type=Path)
    arguments = parser.parse_args()
    reconcile(arguments.pipeline, arguments.trial, arguments.metadata)
