import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from rdflib import Literal, Namespace, RDF, URIRef
from rdflib.namespace import DCTERMS, OWL, RDFS, SOSA, XSD

from chemical_schema import export_chemicals, inventory
from test_chemical_schema import HAS_ATTRIBUTE, SCHEMA, annotations, assert_external_vocabulary, property_values, rank


HOCOFAISAN = URIRef('https://github.com/oolonek/hocofaisan')
ANNOTATION = URIRef(f'{HOCOFAISAN}/blob/1cdf95c05ba9ca419555701de09bde46a040ba81/TECHNICAL.md#reference-preparation-and-annotation')
WIKIDATA = Namespace('http://www.wikidata.org/entity/')
DIRECT = Namespace('http://www.wikidata.org/prop/direct/')
FILES = Namespace('https://github.com/commons-research/ms2kg-process-comparison#10018590/file/')
SIRIUS = URIRef('https://v6.docs.sirius-ms.io/methods-background/#CSIFingerID')
MATCHER = URIRef('https://github.com/earth-metabolome-initiative/spectral-matcher')
LOTUS_ORDER = URIRef(f'{MATCHER}/blob/f310129b2f5b368f6e56276963911cc94da47576/TECHNICAL.md#rank-imported-sirius-candidates-with-lotus-occurrences')
SIRIUS_HEADER = ['mappingFeatureId', 'structurePerIdRank', 'CSI:FingerIDScore', 'InChIkey2D', 'InChI', 'smiles', 'name', 'adduct', 'molecularFormula', 'formulaId']


def sirius_fixture(trial):
    """Write a SIRIUS branch in which LOTUS order promotes the second candidate of feature 5."""
    folder = trial / 'flock/sirius/VGF151_E05_pos'
    folder.mkdir(parents=True)
    rows = [['5', '1', '-40.5', 'AAAAAAAAAAAAAA', 'InChI=1S/A', 'CCN', 'first', '[M + H]+', 'C2H7N', '5--1'],
            ['5', '2', '-41.0', 'BBBBBBBBBBBBBB', 'InChI=1S/B', 'CCO', 'second', '[M + Na]+', 'C2H6O', '5--2'],
            ['7', '1', '-90.0', 'CCCCCCCCCCCCCC', 'InChI=1S/C', 'CC', 'alone', '[M + H]+', 'C2H6', '7--1']]
    (folder / 'structure_identifications_all.tsv').write_text(
        '\n'.join('\t'.join(row) for row in [SIRIUS_HEADER, *rows]) + '\n', encoding='utf-8')
    features = {'5': [{'structurePerIdRank': 1, 'CSI:FingerIDScore': '-40.5', 'InChIkey2D': 'AAAAAAAAAAAAAA', 'formulaId': '5--1'},
                      {'structurePerIdRank': 2, 'CSI:FingerIDScore': '-41.0', 'InChIkey2D': 'BBBBBBBBBBBBBB', 'formulaId': '5--2'}],
                '7': [{'structurePerIdRank': 1, 'CSI:FingerIDScore': '-90.0', 'InChIkey2D': 'CCCCCCCCCCCCCC', 'formulaId': '7--1'}],
                '9': []}
    order = {'5': [{'row': 1, 'structurePerIdRank': 2, 'combined_score': 8.0}, {'row': 0, 'structurePerIdRank': 1, 'combined_score': 0.5}],
             '7': [{'row': 0, 'structurePerIdRank': 1, 'combined_score': 0.0}], '9': []}
    (folder / 'lotus_ranked.json').write_text(json.dumps({'features': features, 'lotus_order': order}), encoding='utf-8')
    with sqlite3.connect(trial / 'flock/wikidata/chemicals.sqlite') as snapshot:
        snapshot.executescript('''
            INSERT INTO wikidata_chemical_index VALUES ('AAAAAAAAAAAAAA-UHFFFAOYSA-N', 'Q201', 'first item'),
                ('BBBBBBBBBBBBBB-UHFFFAOYSA-N', 'Q202', 'second item'), ('BBBBBBBBBBBBBB-REOHCLBHSA-N', 'Q203', 'second isomer'),
                ('BBBBBBBBBBBBBC-UHFFFAOYSA-N', 'Q204', 'neighbour');
        ''')


def flock_fixture(trial):
    (trial / 'flock').mkdir()
    with sqlite3.connect(trial / 'flock/toy.sqlite') as store:
        store.executescript('''
            CREATE TABLE datasets (id INTEGER PRIMARY KEY);
            CREATE TABLE sample_rows (dataset_id, row_number, sample_id, attributes_json, taxon_id);
            CREATE TABLE spectrum_files (dataset_id, row_number, filename, column_name);
            CREATE TABLE taxa (id INTEGER PRIMARY KEY, name);
            CREATE TABLE taxon_resolutions (taxon_id INTEGER PRIMARY KEY, qid);
            CREATE TABLE annotation_runs (id INTEGER PRIMARY KEY, dataset_id, filename, status);
            CREATE TABLE annotation_features (run_id, feature_id, hit_count, status, PRIMARY KEY(run_id, feature_id));
            CREATE TABLE annotation_hits (run_id, feature_id, rank, library_spectrum_id, library_name, library_inchikey,
                library_headers_json, spectral_score, combined_score, matched_short_inchikey, matched_lotus_inchikey,
                matched_lotus_structure_wikidata, PRIMARY KEY(run_id, feature_id, rank));
            CREATE TABLE chemical_lookups (inchikey PRIMARY KEY, status);
            CREATE TABLE chemical_entities (inchikey, wikidata_qid, name, PRIMARY KEY(inchikey, wikidata_qid));
            CREATE TABLE chemical_pubchem_ids (inchikey, wikidata_qid, pubchem_cid, PRIMARY KEY(inchikey, wikidata_qid, pubchem_cid));
            INSERT INTO datasets VALUES (2);
            INSERT INTO sample_rows VALUES (2, 1, 'VGF151_E05', '{"sample_type":"sample","source_taxon":""}', NULL),
                (2, 2, 'VGF138_A01', '{"sample_type":"qc","source_taxon":""}', NULL);
            INSERT INTO spectrum_files VALUES (2, 1, 'VGF151_E05_pos.mzXML', 'sample_filename_pos'),
                (2, 2, 'VGF138_A01_pos.mzXML', 'sample_filename_pos');
            INSERT INTO annotation_runs VALUES (9, 2, 'VGF151_E05_pos.mzXML', 'hits'), (4, 2, 'VGF138_A01_pos.mzXML', 'hits');
            INSERT INTO annotation_features VALUES (9, '1', 2, 'hits'), (4, '1', 1, 'hits'), (9, '2', 0, 'no_hits');
            INSERT INTO annotation_hits VALUES
                (9, '1', 1, 'spectrum-77', 'serine', 'MTCFGRXMJLQNBG-UHFFFAOYSA-N',
                 '{"SMILES":"NC(CO)C(O)=O","INCHI":"InChI=1S/C3H7NO3/c4-2(1-5)3(6)7/h2,5H,1,4H2,(H,6,7)","MOLECULAR_FORMULA":"C3H7NO3","ADDUCT":"[M+H]+"}',
                 0.31, 1.31, 'MTCFGRXMJLQNBG', 'MTCFGRXMJLQNBG-REOHCLBHSA-N', 'http://www.wikidata.org/entity/Q103'),
                (9, '1', 2, 'spectrum-80', 'unresolved', 'MTCFGRXMJLQNBG-UWTATZPHSA-N', '{}', 0.2, 0.2,
                 'QNAYBMKLOCPYGJ', 'QNAYBMKLOCPYGJ-REOHCLBHSA-N', 'http://www.wikidata.org/entity/Q104'),
                (4, '1', 1, 'spectrum-14', 'partial', 'QNAYBMKLOCPYGJ', '{}', 0.1, 1.1, 'QNAYBMKLOCPYGJ',
                 'QNAYBMKLOCPYGJ-REOHCLBHSA-N', 'http://www.wikidata.org/entity/Q104');
            INSERT INTO chemical_lookups VALUES ('MTCFGRXMJLQNBG-UHFFFAOYSA-N', 'ambiguous'), ('MTCFGRXMJLQNBG-UWTATZPHSA-N', 'not_found');
            INSERT INTO chemical_entities VALUES ('MTCFGRXMJLQNBG-UHFFFAOYSA-N', 'Q101', 'Index label one'),
                ('MTCFGRXMJLQNBG-UHFFFAOYSA-N', 'Q102', 'Index label two');
            INSERT INTO chemical_pubchem_ids VALUES ('MTCFGRXMJLQNBG-UHFFFAOYSA-N', 'Q101', '20001'),
                ('MTCFGRXMJLQNBG-UHFFFAOYSA-N', 'Q101', '20002');
        ''')
    (trial / 'flock/wikidata').mkdir()
    with sqlite3.connect(trial / 'flock/wikidata/chemicals.sqlite') as snapshot:
        snapshot.executescript('''
            CREATE TABLE wikidata_chemical_index (inchikey TEXT NOT NULL, wikidata_qid TEXT NOT NULL, name TEXT,
                PRIMARY KEY(inchikey, wikidata_qid)) WITHOUT ROWID;
            INSERT INTO wikidata_chemical_index VALUES ('MTCFGRXMJLQNBG-UHFFFAOYSA-N', 'Q101', 'Index label one'),
                ('MTCFGRXMJLQNBG-REOHCLBHSA-N', 'Q103', 'L-serine'), ('MTCFGRXMJLQNBG-MDZDMXLPSA-N', 'Q105', 'D-serine'),
                ('QNAYBMKLOCPYGJ-REOHCLBHSA-N', 'Q104', 'partial item'), ('MTCFGRXMJLQNBH-UHFFFAOYSA-N', 'Q109', 'neighbour');
        ''')


class FlockChemicalExportTest(unittest.TestCase):
    def test_library_hits_link_every_wikidata_item_of_their_connectivity_block(self):
        with tempfile.TemporaryDirectory() as scratch:
            trial = Path(scratch)
            flock_fixture(trial)
            graph = export_chemicals('flock', trial)
        assert_external_vocabulary(self, graph)
        observations = annotations(graph)
        self.assertEqual(len(observations), 3)
        results = {graph.value(observation, SOSA.hasResult, any=False) for observation in observations}
        self.assertEqual(len(results), 3)

        matched, = results.intersection(graph.subjects(DIRECT.P235, Literal('MTCFGRXMJLQNBG-UHFFFAOYSA-N')))
        self.assertEqual(set(graph.objects(matched, RDFS.seeAlso)), {WIKIDATA.Q101, WIKIDATA.Q102, WIKIDATA.Q103, WIKIDATA.Q105})
        self.assertEqual(set(graph.objects(matched, DCTERMS.source)), {Literal('Wikidata index'), Literal('LOTUS'), Literal('Wikidata chemical snapshot')})
        self.assertEqual(inventory(graph), (3, 3, {
            'full InChIKeys': {'MTCFGRXMJLQNBG-UHFFFAOYSA-N', 'MTCFGRXMJLQNBG-UWTATZPHSA-N'},
            'connectivity blocks': {'MTCFGRXMJLQNBG', 'QNAYBMKLOCPYGJ'},
            'full-key Wikidata items': {WIKIDATA.Q101, WIKIDATA.Q102},
            'other Wikidata associations': {WIKIDATA.Q101, WIKIDATA.Q103, WIKIDATA.Q104, WIKIDATA.Q105},
        }))
        self.assertFalse(list(graph.triples((WIKIDATA.Q109, None, None))))
        self.assertIn((matched, DIRECT.P234, Literal('InChI=1S/C3H7NO3/c4-2(1-5)3(6)7/h2,5H,1,4H2,(H,6,7)')), graph)
        self.assertIn((matched, SCHEMA.smiles, Literal('NC(CO)C(O)=O')), graph)
        self.assertEqual(set(graph.objects(matched, RDFS.label)), {Literal('serine')})
        self.assertIn((matched, DIRECT.P274, Literal('C3H7NO3')), graph)
        self.assertFalse(list(graph.objects(matched, DIRECT.P233)))
        self.assertFalse(list(graph.objects(matched, DIRECT.P2017)))
        self.assertEqual({str(value) for value in graph.objects(WIKIDATA.Q101, DIRECT.P662)}, {'20001', '20002'})
        self.assertIn((WIKIDATA.Q101, RDFS.label, Literal('Index label one')), graph)
        self.assertFalse(list(graph.objects(WIKIDATA.Q102, DIRECT.P662)))
        self.assertEqual(set(graph.objects(WIKIDATA.Q102, DIRECT.P235)), {Literal('MTCFGRXMJLQNBG-UHFFFAOYSA-N')})
        self.assertEqual(set(graph.objects(WIKIDATA.Q103, DIRECT.P235)), {Literal('MTCFGRXMJLQNBG-REOHCLBHSA-N')})

        unresolved, = results.intersection(graph.subjects(DIRECT.P235, Literal('MTCFGRXMJLQNBG-UWTATZPHSA-N')))
        self.assertEqual(set(graph.objects(unresolved, RDFS.seeAlso)), {WIKIDATA.Q101, WIKIDATA.Q103, WIKIDATA.Q105})

        partial, = (result for result in results if property_values(graph, result, SCHEMA.identifier, 'InChIKey connectivity block') == [Literal('QNAYBMKLOCPYGJ')])
        self.assertFalse(list(graph.objects(partial, DIRECT.P235)))
        self.assertEqual(set(graph.objects(partial, RDFS.seeAlso)), {WIKIDATA.Q104})
        self.assertFalse(list(graph.triples((None, OWL.sameAs, None))))

        observation, = graph.subjects(SOSA.hasResult, matched)
        self.assertIn((observation, DCTERMS.source, Literal('spectrum-77')), graph)
        self.assertEqual(graph.value(observation, SOSA.usedProcedure, any=False), ANNOTATION)
        self.assertEqual(graph.value(observation, SOSA.madeBySensor, any=False), HOCOFAISAN)
        self.assertEqual(property_values(graph, observation, HAS_ATTRIBUTE, 'combined_score'), [Literal('1.31', datatype=XSD.decimal)])
        self.assertEqual(rank(graph, observation), Literal('1.0', datatype=XSD.decimal))
        self.assertEqual(property_values(graph, observation, HAS_ATTRIBUTE, 'ADDUCT'), [Literal('[M+H]+')])
        feature, = graph.objects(observation, SOSA.hasFeatureOfInterest)
        self.assertIn((feature, DCTERMS.identifier, Literal('1')), graph)
        self.assertIn((feature, DIRECT.P144, FILES['VGF151_E05_pos.mzXML']), graph)
        unresolved_observation, = graph.subjects(SOSA.hasResult, unresolved)
        self.assertIn((unresolved_observation, SOSA.hasFeatureOfInterest, feature), graph)
        partial_observation, = graph.subjects(SOSA.hasResult, partial)
        partial_feature, = graph.objects(partial_observation, SOSA.hasFeatureOfInterest)
        self.assertNotEqual(feature, partial_feature)
        self.assertIn((partial_feature, DIRECT.P144, FILES['VGF138_A01_pos.mzXML']), graph)

    def test_missing_reported_hit_fails_instead_of_exporting_partial_inventory(self):
        with tempfile.TemporaryDirectory() as scratch:
            trial = Path(scratch)
            flock_fixture(trial)
            with sqlite3.connect(trial / 'flock/toy.sqlite') as store:
                store.execute('DELETE FROM annotation_hits WHERE run_id = 9 AND rank = 2')
            with self.assertRaisesRegex(ValueError, 'hit count'):
                export_chemicals('flock', trial)

    def test_sirius_candidates_enter_once_in_native_order_and_once_in_lotus_order(self):
        with tempfile.TemporaryDirectory() as scratch:
            trial = Path(scratch)
            flock_fixture(trial)
            sirius_fixture(trial)
            graph = export_chemicals('flock', trial)
        top = {}
        for observation in annotations(graph):
            procedure = graph.value(observation, SOSA.usedProcedure, any=False)
            if procedure in (SIRIUS, LOTUS_ORDER):
                feature = str(graph.value(graph.value(observation, SOSA.hasFeatureOfInterest, any=False), DCTERMS.identifier, any=False))
                result = graph.value(observation, SOSA.hasResult, any=False)
                top[procedure, feature] = (str(graph.value(result, RDFS.label, any=False)), set(graph.objects(result, RDFS.seeAlso)),
                                           rank(graph, observation), graph.value(observation, SOSA.madeBySensor, any=False))
        self.assertEqual(top, {
            (SIRIUS, '5'): ('first', {WIKIDATA.Q201}, Literal('1.0', datatype=XSD.decimal), WIKIDATA.Q124358188),
            (LOTUS_ORDER, '5'): ('second', {WIKIDATA.Q202, WIKIDATA.Q203}, Literal('1.0', datatype=XSD.decimal), MATCHER),
            (SIRIUS, '7'): ('alone', set(), Literal('1.0', datatype=XSD.decimal), WIKIDATA.Q124358188),
            (LOTUS_ORDER, '7'): ('alone', set(), Literal('1.0', datatype=XSD.decimal), MATCHER),
        })
        assert_external_vocabulary(self, graph)
        self.assertEqual(graph.value(SIRIUS, RDFS.label, any=False), Literal('SIRIUS CSI:FingerID'))
        self.assertEqual(graph.value(LOTUS_ORDER, RDFS.label, any=False), Literal('SIRIUS CSI:FingerID reordered by LOTUS occurrences'))

    def test_sirius_rows_that_disagree_with_the_ranked_candidates_stop_the_export(self):
        with tempfile.TemporaryDirectory() as scratch:
            trial = Path(scratch)
            flock_fixture(trial)
            sirius_fixture(trial)
            summary = trial / 'flock/sirius/VGF151_E05_pos/structure_identifications_all.tsv'
            summary.write_text(summary.read_text(encoding='utf-8').replace('BBBBBBBBBBBBBB', 'DDDDDDDDDDDDDD'), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'disagree'):
                export_chemicals('flock', trial)
