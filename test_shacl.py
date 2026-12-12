"""Conformance examples for a third pipeline that uses no benchmark instance identifiers."""

import unittest
from pathlib import Path

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDFS, SOSA

from schema.validate import validate_graph


EXAMPLE = Namespace('urn:third:')
DIRECT = Namespace('http://www.wikidata.org/prop/direct/')
SHAPES = Path(__file__).resolve().parent / 'schema/shapes-v3.ttl'
TRIAL = '''
@prefix : <urn:third:> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix dwc: <http://rs.tdwg.org/dwc/terms/> .
@prefix obo: <http://purl.obolibrary.org/obo/> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix sosa: <http://www.w3.org/ns/sosa/> .
@prefix wd: <http://www.wikidata.org/entity/> .
@prefix wdt: <http://www.wikidata.org/prop/direct/> .
:extract a sosa:Sample ; wdt:P31 wd:Q485146 ; wdt:P217 "extract-17" ; dct:type "sample" ; dwc:verbatimIdentification "unresolved plant" .
:acquisition a sosa:Observation ; sosa:hasFeatureOfInterest :extract ; sosa:observedProperty wd:Q2360668 ; sosa:usedProcedure :gcms ;
    wdt:P1552 obo:MS_1000130 ; sosa:hasResult :raw .
:raw wdt:P31 wd:Q2110223 ; rdfs:label "different.mzML" ; wdt:P4092 "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef" .
:feature dct:identifier "peak-3" ; wdt:P144 :raw .
:call a sosa:Observation ; dct:identifier "hit-1" ; sosa:hasFeatureOfInterest :feature ; sosa:observedProperty wd:Q500256 ;
    sosa:usedProcedure :method ; sosa:madeBySensor :software ; sosa:hasResult :candidate .
'''


class SharedProfileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shapes = Graph().parse(SHAPES)

    def test_unresolved_identity_and_unfamiliar_method_are_valid(self):
        validate_graph(Graph().parse(data=TRIAL, format='turtle'), self.shapes)

    def test_a_candidate_may_point_to_several_wikidata_items_with_their_own_keys(self):
        graph = Graph().parse(data=TRIAL, format='turtle')
        graph.add((EXAMPLE.candidate, DIRECT.P235, Literal('AAAAAAAAAAAAAA-BBBBBBBBBB-C')))
        for item, key in [('Q10', 'AAAAAAAAAAAAAA-BBBBBBBBBB-C'), ('Q11', 'AAAAAAAAAAAAAA-DDDDDDDDDD-C')]:
            graph.add((EXAMPLE.candidate, RDFS.seeAlso, URIRef('http://www.wikidata.org/entity/' + item)))
            graph.add((URIRef('http://www.wikidata.org/entity/' + item), DIRECT.P235, Literal(key)))
        validate_graph(graph, self.shapes)

    def test_broken_annotation_paths_and_identity_claims_are_rejected(self):
        for change in (
            lambda graph: graph.remove((EXAMPLE.call, SOSA.usedProcedure, None)),
            lambda graph: graph.remove((EXAMPLE.call, SOSA.madeBySensor, None)),
            lambda graph: graph.set((EXAMPLE.feature, DIRECT.P144, EXAMPLE.unmeasured)),
            lambda graph: graph.remove((EXAMPLE.acquisition, SOSA.hasResult, None)),
            lambda graph: graph.remove((EXAMPLE.acquisition, DIRECT.P1552, None)),
            lambda graph: graph.add((EXAMPLE.extract, SOSA.isSampleOf, Literal('Q42'))),
            lambda graph: graph.remove((EXAMPLE.extract, DIRECT.P217, None)),
            lambda graph: graph.add((EXAMPLE.candidate, DIRECT.P235, Literal('ABCDEFGHIJKLMN'))),
            lambda graph: graph.add((EXAMPLE.candidate, RDFS.seeAlso, EXAMPLE.unsourced)),
        ):
            graph = Graph().parse(data=TRIAL, format='turtle')
            change(graph)
            with self.subTest(line=change.__code__.co_firstlineno), self.assertRaisesRegex(ValueError, 'Constraint Violation'):
                validate_graph(graph, self.shapes)

    def test_features_annotations_candidates_and_values_must_be_iris(self):
        valued = TRIAL + ':call <http://semanticscience.org/resource/SIO_000008> :score .\n' \
                         ':score a <https://schema.org/PropertyValue> ; <https://schema.org/propertyID> "score" ; <https://schema.org/value> 0.5 .\n'
        validate_graph(Graph().parse(data=valued, format='turtle'), self.shapes)
        for name in (':feature', ':call', ':candidate', ':score'):
            with self.subTest(node=name), self.assertRaisesRegex(ValueError, 'Constraint Violation'):
                validate_graph(Graph().parse(data=valued.replace(name, '_:' + name[1:]), format='turtle'), self.shapes)

    def test_an_unrelated_graph_does_not_pass_without_a_target(self):
        graph = Graph().add((EXAMPLE.note, RDFS.seeAlso, URIRef('urn:other:note')))
        with self.assertRaisesRegex(ValueError, 'The trial must contain at least one mass spectrometry acquisition'):
            validate_graph(graph, self.shapes)
