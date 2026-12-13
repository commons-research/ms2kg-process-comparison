import sqlite3
import tempfile
import unittest
from pathlib import Path

from rdflib import Literal, Namespace, RDF, URIRef
from rdflib.compare import isomorphic
from rdflib.namespace import DCTERMS, RDFS, SOSA, XSD

from chemical_schema import export_chemicals, inventory
from test_chemical_schema import HAS_ATTRIBUTE, SCHEMA, annotations, assert_external_vocabulary, property_values, rank
from test_shared_schema import native_trial, write_table


SIRIUS = Namespace('https://v6.docs.sirius-ms.io/methods-background/#')
SEARCH_MODE = Namespace('https://github.com/sirius-ms/sirius/blob/v6.5.4/sirius-sdk/sirius-sdk.openapi/docs/SpectralMatchType.md#')
ENPKG = URIRef('https://github.com/enpkg/enpkg_full')
REWEIGHTING = URIRef(f'{ENPKG}/blob/61986cdc8be7fcc6a20489db1a34c55b0357096e/03_enpkg_mn_isdb_isdb_taxo/README.md')
MS1_MATCH = URIRef(f'{ENPKG}/blob/61986cdc8be7fcc6a20489db1a34c55b0357096e/03_enpkg_mn_isdb_isdb_taxo/src/ms1_matcher.py')
WD = Namespace('http://www.wikidata.org/entity/')
WDT = Namespace('http://www.wikidata.org/prop/direct/')
SAMPLE = 'VGF151_E05'
SIRIUS_HEADER = ['mappingFeatureId', 'structurePerIdRank', 'CSI:FingerIDScore', 'InChIkey2D', 'InChI', 'smiles', 'name', 'adduct', 'molecularFormula', 'pubchemids']
ISDB_HEADER = ['', 'feature_id', 'rank_final', 'final_score', 'libname', 'short_inchikey', 'structure_smiles_2D', 'adduct', 'structure_molecular_formula']


def chemical_trial(trial):
    native_trial(trial)
    positive = trial / 'enpkg/data/output/individual_analysis' / SAMPLE / 'pos'
    sirius = positive / f'{SAMPLE}_WORKSPACE_SIRIUS/structure_identifications.tsv'
    isdb = positive / 'isdb' / f'{SAMPLE}_isdb_reweighted_flat_pos.tsv'
    write_table(sirius, SIRIUS_HEADER, [
        ['1', '1', '-17.1', 'JVTAAEKCZFNVCJ', 'InChI=1S/C4H10O/c1-3-4(2)5/h4-5H,3H2,1-2H3', 'CCC(C)O', '2-butanol', '[M + H]+', 'C4H10O', '6568'],
        ['1', '2', '-25.6', '', '', 'CCOCC', 'diethyl ether', '[M + H]+', 'C4H10O', ''],
    ])
    write_table(isdb, ISDB_HEADER, [
        ['804', '1', '1', '9.5', 'MS1_match', 'JVTAAEKCZFNVCJ', 'CCC(C)O', 'pos_1_1proton', 'C4H10O'],
        ['603', '1', '1', '9.5', 'ISDB', 'LFQSCWFLJHTTHZ', 'CCO', '', 'C2H6O'],
    ])
    metadata = trial / 'enpkg/sql_db/structures_metadata.db'
    metadata.parent.mkdir()
    with sqlite3.connect(metadata) as connection:
        connection.execute('CREATE TABLE structures_metadata (short_inchikey, smiles, wikidata_id, inchikey, isomeric_smiles)')
        connection.executemany('INSERT INTO structures_metadata VALUES (?, ?, ?, ?, ?)', [
            ('JVTAAEKCZFNVCJ', 'CCC(C)O', 'http://www.wikidata.org/entity/Q101', 'JVTAAEKCZFNVCJ-BYPYZUCNSA-N', 'CC[C@H](C)O'),
            ('JVTAAEKCZFNVCJ', 'CCC(C)O', 'http://www.wikidata.org/entity/Q102', 'JVTAAEKCZFNVCJ-SCSAIBSYSA-N', 'CCC(C)O'),
            ('LFQSCWFLJHTTHZ', 'CCO', 'no_wikidata_match', 'LFQSCWFLJHTTHZ', 'CCO'),
        ])
    return sirius, isdb, metadata


class EnpkgChemicalTest(unittest.TestCase):
    def test_final_candidate_rows_preserve_ties_connectivity_only_matches_and_unresolved_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            trial = Path(directory)
            chemical_trial(trial)
            graph = export_chemicals('enpkg', trial)
            assert_external_vocabulary(self, graph)
            observations = annotations(graph)
            self.assertEqual(len(observations), 4)
            results = {graph.value(observation, SOSA.hasResult, any=False) for observation in observations}
            self.assertEqual(len(results), 4)
            features = {graph.value(observation, SOSA.hasFeatureOfInterest, any=False) for observation in observations}
            self.assertEqual(len(features), 1)
            procedures = {str(graph.value(observation, DCTERMS.identifier, any=False)): graph.value(observation, SOSA.usedProcedure, any=False)
                          for observation in observations}
            self.assertEqual(procedures[f'{SAMPLE}_isdb_reweighted_flat_pos.tsv#1/1/JVTAAEKCZFNVCJ'], MS1_MATCH)
            self.assertEqual(procedures[f'{SAMPLE}_isdb_reweighted_flat_pos.tsv#1/1/LFQSCWFLJHTTHZ'], REWEIGHTING)
            self.assertEqual(graph.value(MS1_MATCH, RDFS.label, any=False), Literal('ENPKG MS1 match with taxonomic filter'))
            self.assertEqual(graph.value(REWEIGHTING, RDFS.label, any=False), Literal('ENPKG ISDB with taxonomic reweighting'))
            expected = {
                'structure_identifications.tsv#1/1/JVTAAEKCZFNVCJ': ('1.0', 'CSI:FingerIDScore', '-17.1', '[M + H]+'),
                'structure_identifications.tsv#1/2': ('2.0', 'CSI:FingerIDScore', '-25.6', '[M + H]+'),
                f'{SAMPLE}_isdb_reweighted_flat_pos.tsv#1/1/JVTAAEKCZFNVCJ': ('1.0', 'final_score', '9.5', 'pos_1_1proton'),
                f'{SAMPLE}_isdb_reweighted_flat_pos.tsv#1/1/LFQSCWFLJHTTHZ': ('1.0', 'final_score', '9.5', ''),
            }
            for observation in observations:
                identifier = str(graph.value(observation, DCTERMS.identifier, any=False))
                position, score_name, score, adduct = expected.pop(identifier)
                self.assertEqual(rank(graph, observation), Literal(position, datatype=XSD.decimal))
                self.assertEqual(property_values(graph, observation, HAS_ATTRIBUTE, score_name), [Literal(score, datatype=XSD.decimal)])
                self.assertEqual(property_values(graph, observation, HAS_ATTRIBUTE, 'adduct'), [Literal(adduct)] if adduct else [])
                if identifier.startswith('structure_identifications'):
                    self.assertFalse(list(graph.objects(observation, DCTERMS.source)))
            self.assertFalse(expected)
            self.assertTrue(any('MS1_match' in str(graph.value(observation, DCTERMS.source)) for observation in observations))
            ambiguous = {result for result in results if property_values(graph, result, SCHEMA.identifier, 'InChIKey connectivity block') == [Literal('JVTAAEKCZFNVCJ')]}
            self.assertEqual(len(ambiguous), 2)
            for result in ambiguous:
                self.assertEqual(set(graph.objects(result, RDFS.seeAlso)), {WD.Q101, WD.Q102})
                self.assertEqual(set(graph.objects(result, DCTERMS.source)), {Literal('ENPKG structure metadata')})
                self.assertFalse(list(graph.objects(result, WDT.P235)))
            # Only the ISDB column is documented as a two-dimensional SMILES.
            self.assertEqual(len(ambiguous & set(graph.subjects(SCHEMA.smiles, Literal('CCC(C)O')))), 1)
            self.assertEqual(len(ambiguous & set(graph.subjects(WDT.P233, Literal('CCC(C)O')))), 1)
            self.assertEqual(inventory(graph), (4, 2, {
                'full InChIKeys': set(), 'connectivity blocks': {'JVTAAEKCZFNVCJ', 'LFQSCWFLJHTTHZ'},
                'full-key Wikidata items': set(), 'other Wikidata associations': {WD.Q101, WD.Q102},
            }))
            self.assertEqual(set(graph.objects(WD.Q101, WDT.P235)), {Literal('JVTAAEKCZFNVCJ-BYPYZUCNSA-N')})
            self.assertEqual(set(graph.objects(WD.Q102, WDT.P235)), {Literal('JVTAAEKCZFNVCJ-SCSAIBSYSA-N')})
            self.assertEqual(set(graph.objects(WD.Q101, WDT.P2017)), {Literal('CC[C@H](C)O')})
            self.assertFalse(list(graph.objects(WD.Q102, WDT.P2017)))
            self.assertFalse(list(graph.subject_objects(WDT.P662)))
            self.assertEqual(len(set(graph.subjects(WDT.P274, Literal('C4H10O'))) & results), 3)
            for predicate, smiles in [(SCHEMA.smiles, 'CCOCC'), (WDT.P233, 'CCO')]:
                unresolved, = set(graph.subjects(predicate, Literal(smiles))) & results
                self.assertFalse(list(graph.objects(unresolved, RDFS.seeAlso)))

    def test_reordered_report_rows_give_the_same_graph(self):
        graphs = []
        for order in (lambda rows: rows, lambda rows: rows[::-1]):
            with tempfile.TemporaryDirectory() as directory:
                trial = Path(directory)
                sirius, isdb, _ = chemical_trial(trial)
                for table in (sirius, isdb):
                    header, *rows = table.read_text(encoding='utf-8').splitlines(keepends=True)
                    table.write_text(header + ''.join(order(rows)), encoding='utf-8')
                graphs.append(export_chemicals('enpkg', trial))
        self.assertTrue(isomorphic(*graphs))

    def test_without_native_reference_database_all_candidates_remain_unresolved(self):
        with tempfile.TemporaryDirectory() as directory:
            trial = Path(directory)
            _, _, metadata = chemical_trial(trial)
            metadata.unlink()
            graph = export_chemicals('enpkg', trial)
            self.assertEqual(len(annotations(graph)), 4)
            self.assertEqual(inventory(graph)[1], 0)

    def test_optional_sirius_reports_keep_de_novo_and_spectral_references_separate(self):
        with tempfile.TemporaryDirectory() as directory:
            trial = Path(directory)
            sirius, _, _ = chemical_trial(trial)
            write_table(sirius.with_name('denovo_structure_identifications.tsv'), SIRIUS_HEADER[:-1], [
                ['1', '3', '-11', 'LFQSCWFLJHTTHZ', '', 'CCO', '', '[M + H]+', 'C2H6O'],
            ])
            header = ['mappingFeatureId', 'spectralMatchRank', 'similarity', 'referenceAdduct', 'referenceSmiles', 'referenceName', 'referenceSplash', 'InChIkey2D', 'analogHit']
            for suffix, analog in [('', 'false'), ('_analog', 'true')]:
                write_table(sirius.with_name(f'spectral_matches{suffix}.tsv'), header, [
                    ['1', '1', '0.8', '[M + H]+', 'CCO', 'ethanol', 'splash10-0002-0900000000-example', 'LFQSCWFLJHTTHZ', analog],
                ])
            graph = export_chemicals('enpkg', trial)
            observations = annotations(graph)
            self.assertEqual(len(observations), 7)
            procedures = {
                'structure_identifications.tsv': {SIRIUS.CSIFingerID},
                'denovo_structure_identifications.tsv': {SIRIUS.MSNovelist},
                'spectral_matches.tsv': {SEARCH_MODE.L8},
                'spectral_matches_analog.tsv': {SEARCH_MODE.L10},
                f'{SAMPLE}_isdb_reweighted_flat_pos.tsv': {REWEIGHTING, MS1_MATCH},
            }
            for observation in observations:
                report = str(graph.value(observation, DCTERMS.identifier, any=False)).split('#')[0]
                procedure = graph.value(observation, SOSA.usedProcedure, any=False)
                self.assertIn(procedure, procedures[report])
                self.assertEqual(graph.value(observation, SOSA.madeBySensor, any=False), ENPKG if procedure in (REWEIGHTING, MS1_MATCH) else WD.Q124358188)
                if report.startswith('spectral_matches'):
                    self.assertEqual(rank(graph, observation), Literal('1.0', datatype=XSD.decimal))
                    self.assertEqual(property_values(graph, observation, HAS_ATTRIBUTE, 'similarity'), [Literal('0.8', datatype=XSD.decimal)])
                    self.assertEqual(property_values(graph, observation, HAS_ATTRIBUTE, 'referenceAdduct'), [Literal('[M + H]+')])
            assert_external_vocabulary(self, graph)
            self.assertEqual(len(set(graph.subjects(SCHEMA.smiles, Literal('CCO')))), 3)
            self.assertEqual(len(set(graph.subjects(WDT.P233, Literal('CCO')))), 1)

    def test_invalid_native_evidence_rejects_the_export(self):
        for problem in ['missing table', 'wrong header', 'missing feature', 'repeated candidate']:
            with self.subTest(problem=problem), tempfile.TemporaryDirectory() as directory:
                trial = Path(directory)
                sirius, isdb, _ = chemical_trial(trial)
                if problem == 'missing table':
                    sirius.unlink()
                elif problem == 'wrong header':
                    write_table(isdb, ['feature_id', 'rank_final'], [['1', '1']])
                elif problem == 'repeated candidate':
                    write_table(isdb, ISDB_HEADER, [['1', '4', '1', '9.5', 'ISDB', 'LFQSCWFLJHTTHZ', 'CCO', '', 'C2H6O'],
                                                    ['2', '4', '1', '9.0', 'MS1_match', 'LFQSCWFLJHTTHZ', 'CCO', 'pos_1_1proton', 'C2H6O']])
                else:
                    write_table(isdb, ISDB_HEADER, [['4', '', '1', '9.5', 'ISDB', '', 'CCO', '', 'C2H6O']])
                with self.assertRaises((FileNotFoundError, ValueError)):
                    export_chemicals('enpkg', trial)
