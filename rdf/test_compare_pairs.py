"""Exercise the offline export through its public command line."""

import csv
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


DIRECTORY = Path(__file__).resolve().parent
WIKIDATA = 'http://www.wikidata.org/entity/'
FIXTURE = '''
@prefix ex: <https://example.org/> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix schema: <https://schema.org/> .
@prefix sosa: <http://www.w3.org/ns/sosa/> .
@prefix wd: <http://www.wikidata.org/entity/> .
@prefix wdt: <http://www.wikidata.org/prop/direct/> .
ex:alpha sosa:isSampleOf wd:Q1 .
ex:beta sosa:isSampleOf wd:Q2 .
[] a sosa:Observation ; sosa:observedProperty wd:Q2360668 ; sosa:hasFeatureOfInterest ex:alpha ; sosa:hasResult ex:fileA .
[] a sosa:Observation ; sosa:observedProperty wd:Q2360668 ; sosa:hasFeatureOfInterest ex:beta ; sosa:hasResult ex:fileB .
ex:featureA wdt:P144 ex:fileA ; dct:identifier "1" .
ex:featureB wdt:P144 ex:fileB ; dct:identifier "1" .
[] a sosa:Observation ; sosa:observedProperty wd:Q500256 ; sosa:hasFeatureOfInterest ex:featureA ;
   sosa:madeBySensor ex:software ; sosa:usedProcedure ex:methodA ; sosa:hasResult ex:resultA ; wdt:P1352 1.0 .
[] a sosa:Observation ; sosa:observedProperty wd:Q500256 ; sosa:hasFeatureOfInterest ex:featureB ;
   sosa:madeBySensor ex:software ; sosa:usedProcedure ex:methodB ; sosa:hasResult ex:resultB ; wdt:P1352 1.0 .
# Only top-ranked candidates enter the comparison.
[] a sosa:Observation ; sosa:observedProperty wd:Q500256 ; sosa:hasFeatureOfInterest ex:featureA ;
   sosa:madeBySensor ex:software ; sosa:usedProcedure ex:methodA ; sosa:hasResult ex:resultC ; wdt:P1352 2.0 .
ex:resultC rdfs:seeAlso wd:Q15 .
ex:resultA wdt:P235 "AAAAAAAAAAAAAA-BBBBBBBBBB-C" ; rdfs:seeAlso wd:Q10, wd:Q11, wd:Q12 .
ex:resultB schema:identifier [ schema:propertyID "InChIKey connectivity block" ; schema:value "AAAAAAAAAAAAAA" ] ;
    rdfs:seeAlso wd:Q10, wd:Q13 .
# Two sources may record different keys for one item. The strongest agreement describes the association.
wd:Q10 wdt:P235 "AAAAAAAAAAAAAA-BBBBBBBBBB-C", "FFFFFFFFFFFFFF-BBBBBBBBBB-C" .
wd:Q11 wdt:P235 "AAAAAAAAAAAAAA-DDDDDDDDDD-C" .
wd:Q12 wdt:P235 "EEEEEEEEEEEEEE-BBBBBBBBBB-C" .
'''


class PairEvidenceTest(unittest.TestCase):
    def test_associations_follow_each_raw_file_and_compare_only_the_linked_keys(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            for pipeline in ('enpkg', 'flock'):
                trial = directory / pipeline
                trial.mkdir()
                (trial / 'reconciled.ttl').write_text(
                    FIXTURE if pipeline == 'enpkg' else FIXTURE.replace('wd:Q13', 'wd:Q14'), encoding='utf-8')
            report = directory / 'report'
            subprocess.run([sys.executable, DIRECTORY / 'compare_pairs.py', '--input-dir', directory,
                            '--output-dir', report], check=True, timeout=30)
            with (report / 'pair-evidence.tsv').open(encoding='utf-8', newline='') as evidence:
                rows = list(csv.DictReader(evidence, delimiter='\t'))
            self.assertEqual(len(rows), 10)
            for pipeline, exclusive in [('enpkg', 'Q13'), ('flock', 'Q14')]:
                expected = [
                    ('Q1', 'Q10', 'methodA', 'full-key', 'both'),
                    ('Q1', 'Q11', 'methodA', 'connectivity-only', 'both'),
                    ('Q1', 'Q12', 'methodA', 'unverified', 'both'),
                    ('Q2', 'Q10', 'methodB', 'connectivity-only', 'both'),
                    ('Q2', exclusive, 'methodB', 'unverified', pipeline + '-only'),
                ]
                self.assertCountEqual([
                    (row['taxon'], row['chemical'], row['software'], row['procedure'], row['strength'], row['membership'])
                    for row in rows if row['pipeline'] == pipeline
                ], [(WIKIDATA + taxon, WIKIDATA + chemical, 'https://example.org/software',
                     'https://example.org/' + method, strength, membership)
                    for taxon, chemical, method, strength, membership in expected])
            summary = (report / 'pair-summary.md').read_text(encoding='utf-8').splitlines()
            self.assertIn('| 5 | 5 | 4 | 1 | 1 | 6 |', summary)
            self.assertIn('| enpkg | [software](<https://example.org/software>) | All procedures | 5 | 4 | 1 | 1 | 2 | 2 |', summary)
