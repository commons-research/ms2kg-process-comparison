import unittest

from rdflib import BNode, Literal, Namespace, URIRef
from rdflib.namespace import DCTERMS, OWL, RDF, RDFS, SOSA, XSD

from chemical_records import Candidate, Match
from chemical_schema import chemical_graph, inventory


SCHEMA = Namespace('https://schema.org/')
HAS_ATTRIBUTE = URIRef('http://semanticscience.org/resource/SIO_000008')
DIRECT = Namespace('http://www.wikidata.org/prop/direct/')
WIKIDATA = Namespace('http://www.wikidata.org/entity/')
STRUCTURE = WIKIDATA.Q500256


def property_values(graph, subject, predicate, name):
    return [value for node in graph.objects(subject, predicate)
            if (node, RDF.type, SCHEMA.PropertyValue) in graph and (node, SCHEMA.propertyID, Literal(name)) in graph
            for value in graph.objects(node, SCHEMA.value)]


def annotations(graph):
    return set(graph.subjects(SOSA.observedProperty, STRUCTURE))


def rank(graph, observation):
    return graph.value(observation, DIRECT.P1352, any=False)


def assert_external_vocabulary(test, graph):
    project = 'https://github.com/commons-research/ms2kg-process-comparison'
    for term in (*graph.predicates(), *graph.objects(None, RDF.type), *graph.objects(None, SOSA.usedProcedure)):
        test.assertFalse(str(term).startswith(project), term)


class ChemicalGraphTest(unittest.TestCase):
    def test_full_and_connectivity_evidence_stay_distinct(self):
        source = Candidate(filename='VGF151_E05_pos.mzXML', feature='1', method='flock', identifier='1', key='QNAYBMKLOCPYGJ-REOHCLBHSA-N', inchi='InChI=1S/C3H7NO2', smiles='CC(N)C(O)=O', rank='1', score='0.63', matches=(
            Match('Q218642', 'QNAYBMKLOCPYGJ-REOHCLBHSA-N', 'Wikidata index'),
            Match('Q236975', 'QNAYBMKLOCPYGJ-UWTATZPHSA-N', 'LOTUS'),
            Match('Q105', '', 'reported association without key'),
        ))
        graph = chemical_graph('flock', [source])
        observation, = annotations(graph)
        self.assertIn((observation, RDF.type, SOSA.Observation), graph)
        result, = graph.objects(observation, SOSA.hasResult)
        self.assertEqual({(item, graph.value(item, DIRECT.P235, any=False)) for item in graph.objects(result, RDFS.seeAlso)}, {
            (WIKIDATA.Q218642, Literal(source.key)),
            (WIKIDATA.Q236975, Literal('QNAYBMKLOCPYGJ-UWTATZPHSA-N')),
            (WIKIDATA.Q105, None),
        })
        self.assertEqual(set(graph.objects(result, DCTERMS.source)),
                         {Literal('Wikidata index'), Literal('LOTUS'), Literal('reported association without key')})
        self.assertEqual(inventory(graph), (1, 1, {
            'full InChIKeys': {source.key}, 'connectivity blocks': {'QNAYBMKLOCPYGJ'},
            'full-key Wikidata items': {WIKIDATA.Q218642}, 'other Wikidata associations': {WIKIDATA.Q236975, WIKIDATA.Q105},
        }))
        self.assertEqual(set(graph.objects(result, DIRECT.P235)), {Literal(source.key)})
        self.assertIn((result, DIRECT.P234, Literal(source.inchi)), graph)
        self.assertIn((result, SCHEMA.smiles, Literal(source.smiles)), graph)
        self.assertFalse(any(graph.triples((result, DIRECT.P233, None))))
        self.assertFalse(any(graph.triples((None, OWL.sameAs, None))))
        self.assertEqual(rank(graph, observation), Literal('1.0', datatype=XSD.decimal))
        self.assertEqual(property_values(graph, observation, HAS_ATTRIBUTE, 'combined_score'), [Literal('0.63', datatype=XSD.decimal)])
        feature, = graph.objects(observation, SOSA.hasFeatureOfInterest)
        raw = URIRef('https://github.com/commons-research/ms2kg-process-comparison#10018590/file/VGF151_E05_pos.mzXML')
        self.assertIn((feature, DIRECT.P144, raw), graph)
        assert_external_vocabulary(self, graph)

    def test_two_dimensional_smiles_use_the_wikidata_property_only_where_the_source_documents_it(self):
        candidates = [Candidate(filename='VGF151_E05_pos.mzXML', feature='1', method=method, identifier=method, smiles='CCO')
                      for method in ('isdb', 'sirius')]
        graph = chemical_graph('enpkg', candidates)
        by_identifier = {str(graph.value(observation, DCTERMS.identifier)): graph.value(observation, SOSA.hasResult)
                         for observation in annotations(graph)}
        self.assertEqual(set(graph.predicate_objects(by_identifier['isdb'])), {(DIRECT.P233, Literal('CCO'))})
        self.assertEqual(set(graph.predicate_objects(by_identifier['sirius'])), {(SCHEMA.smiles, Literal('CCO'))})

    def test_features_annotations_candidates_and_values_have_stable_iris(self):
        candidates = [
            Candidate(filename='VGF151_E05_pos.mzXML', feature='440', method='sirius', identifier='structure_identifications.tsv#440/1/DNVPQKQSNYMLRS',
                      key='DNVPQKQSNYMLRS', rank='1', score='-46.731', adduct='[M + H]+', matches=(Match('Q103818563', 'DNVPQKQSNYMLRS', 'ENPKG structure metadata'),)),
            Candidate(filename='VGF151_E05_pos.mzXML', feature='440', method='isdb', identifier='VGF151_E05_isdb_reweighted_flat_pos.tsv#440/1/DNVPQKQSNYMLRS',
                      key='DNVPQKQSNYMLRS', rank='1', score='9.5'),
        ]
        graph = chemical_graph('enpkg', candidates)
        self.assertFalse([node for triple in graph for node in triple if isinstance(node, BNode)])
        self.assertEqual(set(graph), set(chemical_graph('enpkg', candidates[::-1])))
        feature = URIRef('https://github.com/commons-research/ms2kg-process-comparison#10018590/feature/enpkg/VGF151_E05_pos.mzXML/440')
        self.assertEqual(set(graph.objects(None, SOSA.hasFeatureOfInterest)), {feature})
        block, = set(graph.objects(None, SCHEMA.identifier))
        self.assertEqual(len(set(graph.subjects(SCHEMA.identifier, block))), 3)
        flock = chemical_graph('flock', [Candidate(filename='VGF151_E05_pos.mzXML', feature='440', method='flock', identifier='3/1', rank='1')])
        self.assertFalse(set(flock.subjects()) & set(graph.subjects()))
