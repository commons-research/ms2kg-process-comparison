import hashlib
import json
import os
import re
import tempfile
import tarfile
import unittest
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from rdflib import Literal, URIRef

from rdf.compare_pairs import compare
from rdf.test_compare_pairs import FIXTURE
from viewer.build import GRAPHS, LOTUS_GRAPH, PAGES, PLAYGROUND, QUERIES, REPOSITORY, build, card, page, query, trial_quads


WIKIDATA = 'http://www.wikidata.org/entity/'
TRIAL_FINISHED = datetime(2026, 12, 12, 21, 7, tzinfo=timezone.utc)
TRIAL_FILE = '2026-12-12T2107Z.rete'
REVISION = '61986cdc8be7fcc6a20489db1a34c55b0357096e'
LOTUS_ROWS = [('Q10', 'AAAAAAAAAAAAAA-BBBBBBBBBB-C', 'ten', 'Q1'), ('Q10', 'AAAAAAAAAAAAAA-BBBBBBBBBB-C', 'decane', 'Q1'),
              ('Q99', 'ZZZZZZZZZZZZZZ-BBBBBBBBBB-C', 'unreported', 'Q1'), ('Q15', 'CCCCCCCCCCCCCC-BBBBBBBBBB-C', 'second rank', 'Q1'),
              ('Q13', 'XXXXXXXXXXXXXX-BBBBBBBBBB-C', 'thirteen', 'Q2'), ('Q11', 'AAAAAAAAAAAAAA-DDDDDDDDDD-C', 'elsewhere', 'Q5')]


def comparison_run(directory, pipelines=('enpkg', 'flock')):
    run = Path(directory) / 'run'
    for pipeline in pipelines:
        trial = run / pipeline
        trial.mkdir(parents=True)
        (trial / 'reconciled.ttl').write_text(
            FIXTURE if pipeline == 'enpkg' else FIXTURE.replace('wd:Q13', 'wd:Q14'), encoding='utf-8')
        native = trial / 'native' / f'graph-{pipeline}.ttl'
        native.parent.mkdir()
        native.write_text(f'<urn:{pipeline}> <urn:p> <urn:o> .\n', encoding='utf-8')
        (trial / 'native.sha256').write_text(f'{hashlib.sha256(native.read_bytes()).hexdigest()}  native/{native.name}\n', encoding='utf-8')
    (run / 'enpkg' / 'enpkg-provenance.json').write_text(json.dumps({'revision': REVISION}), encoding='utf-8')
    (run / 'flock' / 'flock').mkdir(parents=True, exist_ok=True)
    (run / 'flock' / 'flock' / 'sources.lock').write_text(
        'hocofaisan 1d779f55165b1b227e16ebe126ec2675c47203c8 https://github.com/oolonek/hocofaisan.git\n', encoding='utf-8')
    (run / 'flock' / 'flock' / 'references').mkdir()
    (run / 'flock' / 'flock' / 'references' / '230106_frozen_metadata.csv').write_text(
        'structure_wikidata,structure_inchikey,structure_nameTraditional,organism_wikidata,organism_name\n'
        + ''.join(f'{WIKIDATA}{chemical},{key},{name},{WIKIDATA}{taxon},taxon {taxon}\n' for chemical, key, name, taxon in LOTUS_ROWS),
        encoding='utf-8')
    comparison = run / 'comparison.tsv'
    comparison.write_text(
        'pipeline\twall_seconds\tpeak_rss_kib\tnative_distinct_triples\treconciliation_wall_seconds\treconciliation_peak_rss_kib\t'
        'reconciled_distinct_triples\treused_outputs\tload_1min_at_start\tindex_build_seconds\n'
        'enpkg\t350.4\t4194304\t100\t3.2\t1048576\t40\t07_workflow_annotate_sirius from /private/runs/run-old\t1.5\t\n'
        'flock\t60.6\t135266304\t120\t2.1\t524288\t40\t\t0.25\t625.75\n', encoding='utf-8')
    (run / 'host.tsv').write_text('cpu_model\tExample CPU\nlogical_cpus\t64\nmemory_kib\t528482304\n', encoding='utf-8')
    finished = TRIAL_FINISHED.timestamp()
    os.utime(comparison, (finished, finished))
    return run


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attributes):
        if tag == 'a':
            self.links.append(dict(attributes)['href'])


class ViewerQueryTest(unittest.TestCase):
    def test_agreement_summary_reproduces_the_pair_report(self):
        with tempfile.TemporaryDirectory() as directory:
            run = comparison_run(directory)
            compare(run, run)
            rows = {(int(row.pipelines), str(row.onlyIn)): int(row.pairs)
                    for row in trial_quads(run).query(query('agreement-summary'))}
            report = (run / 'pair-summary.md').read_text(encoding='utf-8').splitlines()
        counts = report[report.index('|---:|---:|---:|---:|---:|---:|') + 1]
        enpkg, flock, both, enpkg_only, flock_only, union = map(int, re.findall(r'\d+', counts))
        self.assertEqual(rows, {(2, ''): both, (1, 'enpkg'): enpkg_only, (1, 'flock'): flock_only})

    def test_pair_agreement_lists_each_pair_once_with_the_pipelines_that_report_it(self):
        with tempfile.TemporaryDirectory() as directory:
            rows = list(trial_quads(comparison_run(directory)).query(query('pair-agreement')))
        counts = {(str(row.taxon), str(row.chemical)): int(row.pipelines) for row in rows}
        self.assertEqual(len(rows), len(counts))
        self.assertEqual(counts[WIKIDATA + 'Q2', WIKIDATA + 'Q10'], 2)
        self.assertEqual(counts[WIKIDATA + 'Q2', WIKIDATA + 'Q13'], 1)
        self.assertEqual(sum(count == 2 for count in counts.values()), 4)
        self.assertEqual(len(counts), 6)

    def test_annotation_walk_reaches_the_wikidata_chemical_from_the_sample_taxon(self):
        with tempfile.TemporaryDirectory() as directory:
            rows = list(trial_quads(comparison_run(directory)).query(query('annotation-walk')))
        walks = {(str(row.pipeline), str(row.taxon), str(row.feature), str(row.chemical)) for row in rows}
        self.assertIn((GRAPHS + 'flock', WIKIDATA + 'Q2', '1', WIKIDATA + 'Q14'), walks)
        self.assertIn((GRAPHS + 'enpkg', WIKIDATA + 'Q1', '1', WIKIDATA + 'Q12'), walks)
        self.assertIn((GRAPHS + 'enpkg', WIKIDATA + 'Q1', '1', WIKIDATA + 'Q15'), walks)
        self.assertEqual(len(walks), 12)

    def test_lotus_summary_counts_reported_pairs_that_lotus_documents_for_the_sample_taxon(self):
        with tempfile.TemporaryDirectory() as directory:
            rows = list(trial_quads(comparison_run(directory)).query(query('lotus-summary')))
        summary = {(str(row.pipeline), str(row.method)): (int(row.pairs), int(row.inLotus)) for row in rows}
        self.assertEqual(summary, {
            ('LOTUS', ''): (4, 4),
            ('enpkg', 'https://example.org/methodA'): (3, 1), ('enpkg', 'https://example.org/methodB'): (2, 1),
            ('flock', 'https://example.org/methodA'): (3, 1), ('flock', 'https://example.org/methodB'): (2, 0),
        })

    def test_lotus_pairs_list_every_documented_pair_with_the_methods_that_report_it(self):
        with tempfile.TemporaryDirectory() as directory:
            rows = list(trial_quads(comparison_run(directory)).query(query('lotus-pairs')))
        reported = {(str(row.taxon), str(row.chemical)): set(str(row.reportedBy).split(' | ')) - {''} for row in rows}
        self.assertEqual(len(rows), len(reported))
        self.assertEqual(reported, {
            (WIKIDATA + 'Q1', WIKIDATA + 'Q10'): {'enpkg: https://example.org/methodA', 'flock: https://example.org/methodA'},
            (WIKIDATA + 'Q1', WIKIDATA + 'Q99'): set(), (WIKIDATA + 'Q1', WIKIDATA + 'Q15'): set(),
            (WIKIDATA + 'Q2', WIKIDATA + 'Q13'): {'enpkg: https://example.org/methodB'},
        })


class ViewerBuildTest(unittest.TestCase):
    def test_every_pipeline_graph_is_required(self):
        with tempfile.TemporaryDirectory() as directory:
            run = comparison_run(directory, pipelines=('enpkg', 'flock'))
            (run / 'flock' / 'reconciled.ttl').unlink()
            with self.assertRaisesRegex(FileNotFoundError, 'flock'):
                trial_quads(run)

    def test_each_pipeline_keeps_its_own_named_graph_beside_the_lotus_reference(self):
        with tempfile.TemporaryDirectory() as directory:
            quads = trial_quads(comparison_run(directory))
        graphs = {str(graph.identifier): len(graph) for graph in quads.graphs() if len(graph)}
        self.assertEqual(set(graphs), {GRAPHS + 'enpkg', GRAPHS + 'flock', LOTUS_GRAPH})
        self.assertIn((URIRef('https://example.org/featureA'), URIRef('http://purl.org/dc/terms/identifier'), Literal('1')),
                      quads.graph(URIRef(GRAPHS + 'flock')))

    def test_an_existing_trial_file_is_never_replaced(self):
        with tempfile.TemporaryDirectory() as directory:
            run = comparison_run(directory)
            site = Path(directory) / 'site'
            existing = site / 'toy-0.2' / TRIAL_FILE
            existing.parent.mkdir(parents=True)
            existing.write_bytes(b'published')

            def rete(*arguments):
                raise AssertionError('rete must not run')

            with self.assertRaises(FileExistsError):
                build(run, site, rete)
            self.assertEqual(existing.read_bytes(), b'published')
            self.assertFalse((site / 'index.html').exists())

    def test_a_new_trial_replaces_the_earlier_trial_file_and_the_page(self):
        with tempfile.TemporaryDirectory() as directory:
            run = comparison_run(directory)
            site = Path(directory) / 'site'
            earlier = site / 'toy-0.2' / '2026-12-12T0905Z.rete'
            earlier.parent.mkdir(parents=True)
            earlier.write_bytes(b'earlier trial')

            def rete(directory, quads, description, target):
                target.write_bytes(b'later trial')

            self.assertEqual(build(run, site, rete), site / 'toy-0.2' / TRIAL_FILE)
            stamp = TRIAL_FILE.removesuffix('.rete')
            archives = [f'{stamp}-enpkg-native.tar.gz', f'{stamp}-flock-native.tar.gz']
            self.assertEqual(sorted(path.name for path in (site / 'toy-0.2').iterdir()), sorted([TRIAL_FILE, *archives]))
            with tarfile.open(site / 'toy-0.2' / archives[1]) as archive:
                self.assertEqual(sorted(archive.getnames()), ['native.sha256', 'native/graph-flock.ttl'])
                self.assertEqual(archive.extractfile('native/graph-flock.ttl').read(), b'<urn:flock> <urn:p> <urn:o> .\n')
            html = (site / 'index.html').read_text(encoding='utf-8')
            self.assertIn(f'{PAGES}/toy-0.2/{TRIAL_FILE}', html)
            for name in archives:
                self.assertIn(f'{PAGES}/toy-0.2/{name}', html)

    def test_page_reports_cost_agreement_and_lotus_coverage_of_the_trial(self):
        with tempfile.TemporaryDirectory() as directory:
            run = comparison_run(directory)
            html = page(run, TRIAL_FINISHED, trial_quads(run))
        self.assertIn('<tr><td>enpkg</td><td>350</td><td></td><td>4.0</td><td>100</td><td>40</td><td>1.5</td><td>07_workflow_annotate_sirius</td></tr>', html)
        self.assertIn('<tr><td>flock</td><td>61</td><td>626</td><td>129.0</td><td>120</td><td>40</td><td>0.25</td><td></td></tr>', html)
        self.assertNotIn('/private/runs', html)
        self.assertIn('Example CPU, 64 logical CPUs, 504 GiB memory', html)
        self.assertIn('<tr><td>Both pipelines</td><td>4</td></tr><tr><td>enpkg only</td><td>1</td></tr><tr><td>flock only</td><td>1</td></tr>', html)
        self.assertIn('<tr><td>enpkg</td><td>https://example.org/methodA</td><td>3</td><td>1</td></tr>', html)
        self.assertIn('<tr><td>flock</td><td>https://example.org/methodB</td><td>2</td><td>0</td></tr>', html)
        self.assertIn('LOTUS records 4 pairs for the sample taxa', html)
        self.assertIn(f'{REPOSITORY}#keeping-the-comparison-fair', html)
        self.assertIn('https://creativecommons.org/licenses/by/4.0/', html)
        for source in ('10.5281/zenodo.10018590', '10.5281/zenodo.14887271', '10.5281/zenodo.7534071'):
            self.assertIn(f'https://doi.org/{source}', html)

    def test_card_carries_the_licence_and_every_starter_query(self):
        with tempfile.TemporaryDirectory() as directory:
            description = card(comparison_run(directory), TRIAL_FINISHED)
        self.assertEqual(description['license'], 'CC-BY-4.0')
        self.assertEqual(description['created'], '2026-12-12')
        self.assertEqual(description['example_queries'], [query(name) for name, _, _ in QUERIES])

    def test_page_links_open_the_trial_file_with_each_starter_query(self):
        with tempfile.TemporaryDirectory() as directory:
            run = comparison_run(directory)
            html = page(run, TRIAL_FINISHED, trial_quads(run))
        parser = Links()
        parser.feed(html)
        opened = []
        for link in parser.links:
            if link.startswith(PLAYGROUND + '#'):
                fragment = parse_qs(urlsplit(link).fragment)
                self.assertEqual(fragment['url'], [f'{PAGES}/toy-0.2/{TRIAL_FILE}'])
                self.assertEqual(fragment['mode'], ['sparql'])
                opened.append(fragment.get('q', [None])[0])
        self.assertEqual(opened, [query(name) for name, _, _ in QUERIES] + [None])
        self.assertIn(REVISION, html)
        self.assertIn('1d779f55165b1b227e16ebe126ec2675c47203c8', html)


if __name__ == '__main__':
    unittest.main()
