"""Publish one comparison trial as a rete file and the GitHub Pages page that opens it."""

import argparse
import csv
import json
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from urllib.parse import urlencode

from rdflib import Dataset, Literal, URIRef
from rdflib.namespace import RDFS, SOSA

from rdf.compare_pairs import PIPELINES


DIRECTORY = Path(__file__).resolve().parent
REPOSITORY = 'https://github.com/commons-research/ms2kg-process-comparison'
PAGES = 'https://commons-research.github.io/ms2kg-process-comparison'
GRAPHS = f'{REPOSITORY}/graph/'
LOTUS_GRAPH = f'{REPOSITORY}/reference/lotus-230106'
LOTUS = Path('flock/flock/references/230106_frozen_metadata.csv')
FOUND_IN_TAXON = URIRef('http://www.wikidata.org/prop/direct/P703')
INCHIKEY = URIRef('http://www.wikidata.org/prop/direct/P235')
PLAYGROUND = 'https://caviri.github.io/rete/docs/playground.html'
DATASET = 'toy-0.2'
SOURCE = 'https://doi.org/10.5281/zenodo.10018590'
RETE_VERSION = '0.8.1'
RETE = 'ghcr.io/caviri/rete-cli@sha256:f3018699fa20b3c0fa3519b75639d3acd19d004b6d6206f287cc6a2c519ac154'
QUERIES = (
    ('annotation-walk', 'From sample to Wikidata chemical',
     'Each biological sample’s taxon, its raw file, the annotated feature, the candidate and the linked Wikidata chemical, per pipeline.'),
    ('pair-agreement', 'Which pipelines report each pair',
     'Every Wikidata taxon and chemical pair with the pipelines that report it, most widely reported first.'),
    ('agreement-summary', 'How many pairs each pipeline shares',
     'Pairs reported by every pipeline, by several, and by one pipeline only.'),
    ('lotus-summary', 'How many reported pairs LOTUS documents',
     'Per pipeline and annotation method, the taxon and chemical pairs reported and how many the frozen LOTUS records for the sample taxon.'),
    ('lotus-pairs', 'Which LOTUS pairs each method finds',
     'Every pair the frozen LOTUS records for the sample taxon, with the pipelines and methods that report it.'),
)


def query(name):
    """Return the text of a starter query shipped with the viewer."""
    return (DIRECTORY / f'{name}.rq').read_text(encoding='utf-8')


def trial_finished(run):
    return datetime.fromtimestamp((run / 'comparison.tsv').stat().st_mtime, timezone.utc)


def file_name(finished):
    """Name a trial file after the minute its comparison finished, so trials of one day stay apart."""
    return finished.strftime('%Y-%m-%dT%H%MZ') + '.rete'


def trial_quads(run):
    """Put each pipeline's reconciled graph of a run into its own named graph, beside LOTUS occurrences of its taxa."""
    quads = Dataset()
    for pipeline in PIPELINES:
        path = (run / pipeline / 'reconciled.ttl').resolve(strict=True)
        quads.graph(URIRef(GRAPHS + pipeline)).parse(path, format='turtle')
    taxa = {str(taxon) for _, _, taxon, _ in quads.quads((None, SOSA.isSampleOf, None, None))}
    lotus = quads.graph(URIRef(LOTUS_GRAPH))
    with (run / LOTUS).open(encoding='utf-8', newline='') as stream:
        for row in csv.DictReader(stream):
            if row['organism_wikidata'] in taxa:
                chemical = URIRef(row['structure_wikidata'])
                lotus.add((chemical, FOUND_IN_TAXON, URIRef(row['organism_wikidata'])))
                lotus.add((chemical, INCHIKEY, Literal(row['structure_inchikey'])))
                if row['structure_nameTraditional']:
                    lotus.add((chemical, RDFS.label, Literal(row['structure_nameTraditional'])))
    return quads


def file_url(finished):
    return f'{PAGES}/{DATASET}/{file_name(finished)}'


def card(run, finished):
    """Describe the trial file in the Dataset Card that rete embeds in it."""
    return {
        'title': f'MS-to-KG pipelines on ENPKG toy dataset 0.2, trial of {finished:%Y-%m-%d %H:%M} UTC',
        'description': f'Reconciled graphs of {", ".join(PIPELINES)} under the shared schema, one named graph per pipeline, '
                       f'below {GRAPHS}.',
        'license': 'CC0-1.0',
        'source': REPOSITORY,
        'created': finished.date().isoformat(),
        'example_queries': [query(name) for name, _, _ in QUERIES],
    }


def playground_link(finished, text=None):
    fragment = {'url': file_url(finished), 'mode': 'sparql'}
    if text is not None:
        fragment['q'] = text
    return f'{PLAYGROUND}#{urlencode(fragment)}'


def page(run, finished):
    """Write the page that describes a trial and opens its file with each starter query."""
    date = f'{finished:%Y-%m-%d %H:%M} UTC'
    revision = json.loads((run / 'enpkg' / 'enpkg-provenance.json').read_text(encoding='utf-8'))['revision']
    sources = [line.split() for line in (run / 'flock' / 'flock' / 'sources.lock').read_text(encoding='utf-8').splitlines() if line.strip()]
    with (run / 'comparison.tsv').open(encoding='utf-8', newline='') as stream:
        triples = {row['pipeline']: row['reconciled_distinct_triples'] for row in csv.DictReader(stream, delimiter='\t')}
    links = [f'<li><a href="{escape(playground_link(finished, query(name)))}">{escape(title)}</a>. {escape(summary)}</li>'
             for name, title, summary in QUERIES]
    links.append(f'<li><a href="{escape(playground_link(finished))}">Your own SPARQL</a>. '
                 'Name a pipeline with <code>GRAPH &lt;…/graph/enpkg&gt;</code> or compare them with <code>GRAPH ?pipeline</code>.</li>')
    rows = ''.join(f'<tr><td>{escape(pipeline)}</td><td><code>{escape(GRAPHS + pipeline)}</code></td>'
                   f'<td>{escape(triples[pipeline])}</td></tr>' for pipeline in PIPELINES)
    flock = ''.join(f'<li><a href="{escape(url.removesuffix(".git"))}/tree/{escape(commit)}">{escape(name)}</a> '
                    f'<code>{escape(commit[:10])}</code></li>' for name, commit, url in sources)
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MS-to-KG pipeline comparison, ENPKG toy dataset 0.2</title>
<style>body{{font-family:system-ui,sans-serif;max-width:46rem;margin:2rem auto;padding:0 1rem;line-height:1.5}}td,th{{padding:.2rem .6rem;text-align:left}}code{{font-size:.9em}}</style>
</head>
<body>
<h1>MS-to-KG pipeline comparison</h1>
<p>Each pipeline processed the same six raw acquisitions and sample metadata of <a href="{SOURCE}">ENPKG toy dataset 0.2</a>. Its annotations were mapped into the <a href="{REPOSITORY}/blob/main/schema/README.md">shared schema</a>, which names things with Wikidata and links them with SOSA. This page opens the trial of {date} in the <a href="{PLAYGROUND}">rete playground</a>, which queries the file in your browser.</p>
<h2>Explore</h2>
<ul>
{chr(10).join(links)}
</ul>
<h2>Trial of {date}</h2>
<table>
<tr><th>Pipeline</th><th>Named graph</th><th>Triples</th></tr>
{rows}
</table>
<p>ENPKG ran at <a href="https://github.com/enpkg/enpkg_full/tree/{escape(revision)}"><code>{escape(revision[:10])}</code></a>. Flock ran from these sources:</p>
<ul>
{flock}
</ul>
<p>The file <a href="{escape(file_url(finished))}">{DATASET}/{file_name(finished)}</a> was built with rete {RETE_VERSION} and is released under <a href="https://creativecommons.org/publicdomain/zero/1.0/">CC0 1.0</a>. A pair of a taxon and a chemical means a pipeline proposed that chemical for a feature of a sample of that taxon. It does not establish that the chemical occurs. SIRIUS can choose a different top structure for a few features from one trial to the next, so counts shift slightly between trials.</p>
<p>Native graphs are not published. To obtain them, <a href="{REPOSITORY}#run-from-scratch">run the comparison</a> with <code>make compare</code>.</p>
</body>
</html>
'''


def run_rete(directory, quads, description, target):
    """Build a rete file from N-Quads and a Dataset Card with the pinned rete image."""
    subprocess.run(['docker', 'run', '--rm', '--user', f'{os.getuid()}:{os.getgid()}', '-v', f'{directory}:/data', '-w', '/data',
                    RETE, 'build', quads.name, '-o', target.name, '--card-file', description.name],
                   check=True, timeout=1800)


def build(run, site, rete=run_rete):
    """Write a new trial file and the page for it. An existing trial file is never replaced."""
    finished = trial_finished(run)
    target = site / DATASET / file_name(finished)
    if target.exists():
        raise FileExistsError(f'{target} is published already. A trial file is never rebuilt under its name.')
    quads = trial_quads(run)
    html = page(run, finished)
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        quads.serialize(work / 'trial.nq', format='nquads')
        (work / 'card.json').write_text(json.dumps(card(run, finished), indent=2), encoding='utf-8')
        rete(work, work / 'trial.nq', work / 'card.json', work / target.name)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(work / target.name, target)
    (site / 'index.html').write_text(html, encoding='utf-8')
    return target


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True, help='comparison run directory from make compare')
    parser.add_argument('--site', type=Path, required=True, help='directory deployed to GitHub Pages')
    arguments = parser.parse_args()
    try:
        print(build(arguments.run.resolve(), arguments.site.resolve()))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f'Viewer build failed: {error}\n')
