"""Map native structure hypotheses without asserting compounds are present in a sample."""

import re
from decimal import Decimal, InvalidOperation
from urllib.parse import quote

from rdflib import Graph, Literal, Namespace, RDF, RDFS, URIRef
from rdflib.namespace import DCTERMS, SDO, SOSA, XSD

from benchmark_input import INPUT_DIGESTS
from flock.chemicals import read_candidates as read_flock
from legacy_enpkg.chemicals import read_candidates as read_enpkg
from shared_terms import DATA, FILES, WIKIDATA


SIO = Namespace('http://semanticscience.org/resource/')
DIRECT = Namespace('http://www.wikidata.org/prop/direct/')
KEY = re.compile(r'[A-Z]{14}(?:-[A-Z]{10}-[A-Z])?')
CONNECTIVITY_SCHEME = Literal('InChIKey connectivity block')
SIRIUS = Namespace('https://v6.docs.sirius-ms.io/methods-background/#')
SPECTRAL_MODES = Namespace('https://github.com/sirius-ms/sirius/blob/v6.5.4/sirius-sdk/sirius-sdk.openapi/docs/SpectralMatchType.md#')
ENPKG = URIRef('https://github.com/enpkg/enpkg_full')
HOCOFAISAN = URIRef('https://github.com/oolonek/hocofaisan')
FEATURES = Namespace(DATA + 'feature/')
CONNECTIVITY_BLOCKS = Namespace(DATA + 'inchikey-block/')
SPECTRAL_MATCHER = URIRef('https://github.com/earth-metabolome-initiative/spectral-matcher')
METHODS = {
    'sirius': (SIRIUS.CSIFingerID, WIKIDATA.Q124358188, 'CSI:FingerIDScore', 'adduct', SDO.smiles),
    'sirius-denovo': (SIRIUS.MSNovelist, WIKIDATA.Q124358188, 'CSI:FingerIDScore', 'adduct', SDO.smiles),
    'sirius-spectral': (SPECTRAL_MODES.L8, WIKIDATA.Q124358188, 'similarity', 'referenceAdduct', SDO.smiles),
    'sirius-analog': (SPECTRAL_MODES.L10, WIKIDATA.Q124358188, 'similarity', 'referenceAdduct', SDO.smiles),
    'isdb': (URIRef(f'{ENPKG}/blob/61986cdc8be7fcc6a20489db1a34c55b0357096e/03_enpkg_mn_isdb_isdb_taxo/README.md'),
             ENPKG, 'final_score', 'adduct', DIRECT.P233),
    'isdb-ms1': (URIRef(f'{ENPKG}/blob/61986cdc8be7fcc6a20489db1a34c55b0357096e/03_enpkg_mn_isdb_isdb_taxo/src/ms1_matcher.py'),
                 ENPKG, 'final_score', 'adduct', DIRECT.P233),
    'flock': (URIRef(f'{HOCOFAISAN}/blob/1cdf95c05ba9ca419555701de09bde46a040ba81/TECHNICAL.md#reference-preparation-and-annotation'),
              HOCOFAISAN, 'combined_score', 'ADDUCT', SDO.smiles),
    'flock-sirius': (SIRIUS.CSIFingerID, WIKIDATA.Q124358188, 'CSI:FingerIDScore', 'adduct', SDO.smiles),
    'flock-sirius-lotus': (URIRef(f'{SPECTRAL_MATCHER}/blob/f310129b2f5b368f6e56276963911cc94da47576/TECHNICAL.md#rank-imported-sirius-candidates-with-lotus-occurrences'),
                           SPECTRAL_MATCHER, 'combined_score', 'adduct', SDO.smiles),
}
PROCEDURE_LABELS = {
    SIRIUS.CSIFingerID: 'SIRIUS CSI:FingerID',
    SIRIUS.MSNovelist: 'SIRIUS MSNovelist',
    SPECTRAL_MODES.L8: 'SIRIUS spectral library search',
    SPECTRAL_MODES.L10: 'SIRIUS analog spectral search',
    METHODS['isdb'][0]: 'ENPKG ISDB with taxonomic reweighting',
    METHODS['isdb-ms1'][0]: 'ENPKG MS1 match with taxonomic filter',
    METHODS['flock'][0]: 'Hocofaisan spectral search with taxonomic reranking',
    METHODS['flock-sirius-lotus'][0]: 'SIRIUS CSI:FingerID reordered by LOTUS occurrences',
}


def _segment(text):
    return quote(text, safe='')


def _add_property_value(graph, subject, predicate, node, field, value):
    graph.add((subject, predicate, node))
    graph.add((node, RDF.type, SDO.PropertyValue))
    graph.add((node, SDO.propertyID, field))
    graph.add((node, SDO.value, value))


def add_key(graph, subject, key):
    if key:
        if not KEY.fullmatch(key):
            raise ValueError(f'Invalid reported InChIKey or connectivity block {key!r}')
        if len(key) == 27:
            graph.add((subject, DIRECT.P235, Literal(key)))
        else:
            _add_property_value(graph, subject, SDO.identifier, CONNECTIVITY_BLOCKS[key], CONNECTIVITY_SCHEME, Literal(key))


def _decimal(field, value):
    try:
        number = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError(f'Invalid {field} value {value!r}') from error
    if not number.is_finite():
        raise ValueError(f'Nonfinite {field} value {value!r}')
    lexical = format(number, 'f')
    return Literal(lexical if '.' in lexical else lexical + '.0', datatype=XSD.decimal)


def chemical_graph(pipeline, candidates):
    graph = Graph()
    for prefix, namespace in [('sio', SIO), ('schema', SDO), ('wdt', DIRECT), ('wd', WIKIDATA), ('file', FILES)]:
        graph.bind(prefix, namespace)
    features = {}
    described = set()
    identifiers = set()
    for candidate in candidates:
        feature_key = candidate.filename, candidate.feature
        identity = (*feature_key, candidate.method, candidate.identifier)
        if not all(identity) or identity in identifiers:
            raise ValueError(f'Missing or duplicate {pipeline} candidate identity {identity!r}')
        identifiers.add(identity)
        if feature_key not in features:
            if f'msdata/raw/{candidate.filename}' not in INPUT_DIGESTS:
                raise ValueError(f'{pipeline}: unknown raw file {candidate.filename!r}')
            feature = features[feature_key] = FEATURES[f'{pipeline}/{_segment(candidate.filename)}/{_segment(candidate.feature)}']
            graph.add((feature, DCTERMS.identifier, Literal(candidate.feature)))
            graph.add((feature, DIRECT.P144, FILES[quote(candidate.filename, safe='')]))
        observation = URIRef(f'{features[feature_key]}/annotation/{_segment(candidate.method)}/{_segment(candidate.identifier)}')
        result = URIRef(f'{observation}/candidate')
        procedure, software, score_field, adduct_field, smiles = METHODS[candidate.method]
        graph.add((observation, RDF.type, SOSA.Observation))
        graph.add((observation, SOSA.hasFeatureOfInterest, features[feature_key]))
        graph.add((observation, SOSA.observedProperty, WIKIDATA.Q500256))
        graph.add((observation, SOSA.usedProcedure, procedure))
        graph.add((procedure, RDFS.label, Literal(PROCEDURE_LABELS[procedure])))
        graph.add((observation, SOSA.madeBySensor, software))
        graph.add((observation, SOSA.hasResult, result))
        graph.add((observation, DCTERMS.identifier, Literal(candidate.identifier)))
        if candidate.rank != '':
            graph.add((observation, DIRECT.P1352, _decimal('rank', candidate.rank)))
        if candidate.score != '':
            _add_property_value(graph, observation, SIO.SIO_000008, URIRef(f'{observation}/{_segment(score_field)}'),
                                Literal(score_field), _decimal(score_field, candidate.score))
        if candidate.adduct:
            _add_property_value(graph, observation, SIO.SIO_000008, URIRef(f'{observation}/{_segment(adduct_field)}'),
                                Literal(adduct_field), Literal(candidate.adduct))
        for subject, predicate, text in [
            (observation, DCTERMS.source, candidate.evidence),
            (result, DIRECT.P234, candidate.inchi),
            (result, DIRECT.P274, candidate.formula),
            (result, smiles, candidate.smiles),
            (result, RDFS.label, candidate.name),
        ]:
            if text:
                graph.add((subject, predicate, Literal(text)))
        add_key(graph, result, candidate.key)
        for match in candidate.matches:
            if not re.fullmatch(r'Q[1-9][0-9]*', match.qid):
                raise ValueError(f'Invalid reported chemical QID {match.qid!r}')
            item = WIKIDATA[match.qid]
            graph.add((result, RDFS.seeAlso, item))
            graph.add((result, DCTERMS.source, Literal(match.origin)))
            if match in described:
                continue
            described.add(match)
            if match.name:
                graph.add((item, RDFS.label, Literal(match.name)))
            add_key(graph, item, match.key)
            if match.isomeric_smiles:
                graph.add((item, DIRECT.P2017, Literal(match.isomeric_smiles)))
            for identifier in match.pubchem:
                graph.add((item, DIRECT.P662, Literal(identifier)))
    return graph


def export_chemicals(pipeline, trial):
    reader = {'enpkg': read_enpkg, 'flock': read_flock}[pipeline]
    return chemical_graph(pipeline, reader(trial))


def inventory(graph):
    """Count hypotheses separately from the distinct structures those hypotheses describe."""
    full, connectivity, full_items, related_items = set(), set(), set(), set()
    observations = linked = 0
    for observation in graph.subjects(SOSA.observedProperty, WIKIDATA.Q500256):
        result = graph.value(observation, SOSA.hasResult, any=False)
        observations += 1
        key = graph.value(result, DIRECT.P235, any=False)
        if key is not None:
            full.add(str(key))
            connectivity.add(str(key)[:14])
        for identifier in graph.objects(result, SDO.identifier):
            if (identifier, SDO.propertyID, CONNECTIVITY_SCHEME) in graph:
                connectivity.update(map(str, graph.objects(identifier, SDO.value)))
        items = set(graph.objects(result, RDFS.seeAlso))
        exact = {item for item in items if key is not None and (item, DIRECT.P235, key) in graph}
        full_items |= exact
        related_items |= items - exact
        linked += bool(items)
    return observations, linked, {'full InChIKeys': full, 'connectivity blocks': connectivity, 'full-key Wikidata items': full_items, 'other Wikidata associations': related_items}
