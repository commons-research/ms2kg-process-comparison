"""Publish one comparison trial as a rete file and the GitHub Pages page that opens it."""

import argparse
import csv
import gzip
import json
import os
import shutil
import subprocess
import tarfile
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
SOURCES = (('ENPKG toy dataset 0.2', '10.5281/zenodo.10018590'),
           ('ISDB, the in silico spectral database of natural products', '10.5281/zenodo.14887271'),
           ('the frozen LOTUS dataset of 2023-01-06', '10.5281/zenodo.7534071'))
CREDIT = ('Derived from ' + ', '.join(f'{title} (https://doi.org/{doi})' for title, doi in SOURCES)
          + ', all CC BY 4.0, and from Wikidata, CC0 1.0.')
CREDIT_HTML = ('They derive from ' + ', '.join(f'<a href="https://doi.org/{doi}">{escape(title)}</a>' for title, doi in SOURCES)
               + ', all CC BY 4.0, and from Wikidata, CC0 1.0. Credit those sources when reusing these files.')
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
                       f'below {GRAPHS}. {CREDIT}',
        'license': 'CC-BY-4.0',
        'source': REPOSITORY,
        'created': finished.date().isoformat(),
        'example_queries': [query(name) for name, _, _ in QUERIES],
    }


def native_name(finished, pipeline):
    return f'{file_name(finished).removesuffix(".rete")}-{pipeline}-native.tar.gz'


def native_archive(trial, target):
    """Pack a pipeline's native graph files and their checksum manifest byte for byte, with fixed metadata."""
    names = ['native.sha256', *(line.split('  ', 1)[1] for line in (trial / 'native.sha256').read_text(encoding='utf-8').splitlines())]
    with gzip.GzipFile(target, 'wb', mtime=0) as compressed, tarfile.open(fileobj=compressed, mode='w', format=tarfile.PAX_FORMAT) as archive:
        for name in names:
            entry = archive.gettarinfo(trial / name, arcname=name)
            entry.mtime, entry.uid, entry.gid, entry.uname, entry.gname, entry.mode = 0, 0, 0, '', '', 0o644
            with (trial / name).open('rb') as stream:
                archive.addfile(entry, stream)


def playground_link(finished, text=None):
    fragment = {'url': file_url(finished), 'mode': 'sparql'}
    if text is not None:
        fragment['q'] = text
    return f'{PLAYGROUND}#{urlencode(fragment)}'


def _reused_stages(record):
    """Name the stages a trial copied from an earlier trial, leaving out the private run path."""
    return ', '.join(part.split(' from ', 1)[0] for part in record.split('; ') if part)


def _whole(seconds):
    """Round a recorded duration to whole seconds, leaving an unrecorded one empty."""
    return f'{float(seconds):.0f}' if seconds else ''


def _results(run, quads):
    with (run / 'comparison.tsv').open(encoding='utf-8', newline='') as stream:
        measured = {row['pipeline']: row for row in csv.DictReader(stream, delimiter='\t')}
    host = dict(line.split('\t', 1) for line in (run / 'host.tsv').read_text(encoding='utf-8').splitlines())
    cost = ''.join(
        f'<tr><td>{escape(pipeline)}</td><td>{float(row["wall_seconds"]):.0f}</td><td>{_whole(row["index_build_seconds"])}</td>'
        f'<td>{int(row["peak_rss_kib"]) / 1048576:.1f}</td>'
        f'<td>{escape(row["native_distinct_triples"])}</td><td>{escape(row["reconciled_distinct_triples"])}</td>'
        f'<td>{escape(row["load_1min_at_start"])}</td><td>{escape(_reused_stages(row["reused_outputs"]))}</td></tr>'
        for pipeline, row in ((pipeline, measured[pipeline]) for pipeline in PIPELINES))
    machine = (f'{escape(host["cpu_model"])}, {escape(host["logical_cpus"])} logical CPUs, '
               f'{int(host["memory_kib"]) / 1048576:.0f} GiB memory')
    shared = {(int(row.pipelines), str(row.onlyIn)): int(row.pairs) for row in quads.query(query('agreement-summary'))}
    agreement = f'<tr><td>Both pipelines</td><td>{shared.get((len(PIPELINES), ""), 0)}</td></tr>' + ''.join(
        f'<tr><td>{escape(pipeline)} only</td><td>{shared.get((1, pipeline), 0)}</td></tr>' for pipeline in PIPELINES)
    lotus, documented = [], 0
    for row in quads.query(query('lotus-summary')):
        if str(row.pipeline) == 'LOTUS':
            documented = int(row.pairs)
        else:
            lotus.append(f'<tr><td>{escape(str(row.pipeline))}</td><td>{escape(str(row.method))}</td>'
                         f'<td>{int(row.pairs)}</td><td>{int(row.inLotus)}</td></tr>')
    return cost, machine, agreement, ''.join(lotus), documented


def page(run, finished, quads):
    """Write the page that describes a trial, reports its results and opens its file with each starter query."""
    date = f'{finished:%Y-%m-%d %H:%M} UTC'
    revision = json.loads((run / 'enpkg' / 'enpkg-provenance.json').read_text(encoding='utf-8'))['revision']
    sources = [line.split() for line in (run / 'flock' / 'flock' / 'sources.lock').read_text(encoding='utf-8').splitlines() if line.strip()]
    cost, machine, agreement, lotus, documented = _results(run, quads)
    links = [f'<li><a href="{escape(playground_link(finished, query(name)))}">{escape(title)}</a>. {escape(summary)}</li>'
             for name, title, summary in QUERIES]
    links.append(f'<li><a href="{escape(playground_link(finished))}">Your own SPARQL</a>. '
                 'Name a pipeline with <code>GRAPH &lt;…/graph/enpkg&gt;</code> or compare them with <code>GRAPH ?pipeline</code>.</li>')
    flock = ''.join(f'<li><a href="{escape(url.removesuffix(".git"))}/tree/{escape(commit)}">{escape(name)}</a> '
                    f'<code>{escape(commit[:10])}</code></li>' for name, commit, url in sources)
    natives = ', '.join(f'<a href="{escape(f"{PAGES}/{DATASET}/{native_name(finished, pipeline)}")}">{escape(pipeline)}</a>'
                        for pipeline in PIPELINES)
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
<p>Two pipelines turn the same raw LC-MS/MS data into a knowledge graph: <a href="https://github.com/enpkg/enpkg_full">ENPKG</a> and the Isla Gabriola Flock. Each processed the six raw acquisitions and sample metadata of <a href="{SOURCE}">ENPKG toy dataset 0.2</a>. Their annotations were mapped into one <a href="{REPOSITORY}/blob/main/schema/README.md">shared schema</a>, which names things with Wikidata and links them with SOSA, so the two graphs can be queried side by side. Read <a href="{REPOSITORY}#keeping-the-comparison-fair">how the comparison is kept fair</a> before comparing numbers.</p>
<h2>Results of the trial of {date}</h2>
<h3>Cost</h3>
<table>
<tr><th>Pipeline</th><th>Wall time (s)</th><th>Wikidata index rebuild before the run (s)</th><th>Peak memory (GiB)</th><th>Native triples</th><th>Shared-schema triples</th><th>Load at start (1 min)</th><th>Stages reused from an earlier trial</th></tr>
{cost}
</table>
<p>Measured once each, from raw files to the native graph, on {machine}. Flock rebuilds its Wikidata indexes in its untimed preparation, so that rebuild has its own column. The load average shows how busy the shared machine was when each pipeline started.</p>
<h3>Agreement</h3>
<p>Distinct pairs of a sample taxon and a Wikidata chemical, from each method's rank-1 candidates.</p>
<table>
<tr><th>Reported by</th><th>Pairs</th></tr>
{agreement}
</table>
<h3>LOTUS coverage</h3>
<p>LOTUS records {documented} pairs for the sample taxa. For each method, its rank-1 pairs and how many of them LOTUS records.</p>
<table>
<tr><th>Pipeline</th><th>Method</th><th>Pairs</th><th>Recorded in LOTUS</th></tr>
{lotus}
</table>
<h2>Explore the graphs</h2>
<p>This page opens the trial file in the <a href="{PLAYGROUND}">rete playground</a>, which queries it in your browser. Each pipeline's graph is the named graph <code>{GRAPHS}&lt;pipeline&gt;</code>.</p>
<ul>
{chr(10).join(links)}
</ul>
<h2>Versions</h2>
<p>ENPKG ran at <a href="https://github.com/enpkg/enpkg_full/tree/{escape(revision)}"><code>{escape(revision[:10])}</code></a>. Flock ran from these sources:</p>
<ul>
{flock}
</ul>
<h2>Files and licence</h2>
<p>The shared-schema graphs are in <a href="{escape(file_url(finished))}">{DATASET}/{file_name(finished)}</a>, built with rete {RETE_VERSION}. The native graphs, byte for byte with their checksum manifest, are in one archive per pipeline: {natives}. A pair of a taxon and a chemical means a pipeline proposed that chemical for a feature of a sample of that taxon. It does not establish that the chemical occurs. SIRIUS can choose a different top structure for a few features from one trial to the next, so counts shift slightly between trials.</p>
<p>These files are released under <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. {CREDIT_HTML}</p>
</body>
</html>
'''


def run_rete(directory, quads, description, target):
    """Build a rete file from N-Quads and a Dataset Card with the pinned rete image."""
    subprocess.run(['docker', 'run', '--rm', '--user', f'{os.getuid()}:{os.getgid()}', '-v', f'{directory}:/data', '-w', '/data',
                    RETE, 'build', quads.name, '-o', target.name, '--card-file', description.name],
                   check=True, timeout=1800)


def build(run, site, rete=run_rete):
    """Write a new trial file and the page for it, then remove earlier trial files. An existing trial file is never replaced."""
    finished = trial_finished(run)
    target = site / DATASET / file_name(finished)
    if target.exists():
        raise FileExistsError(f'{target} is published already. A trial file is never rebuilt under its name.')
    quads = trial_quads(run)
    html = page(run, finished, quads)
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        quads.serialize(work / 'trial.nq', format='nquads')
        (work / 'card.json').write_text(json.dumps(card(run, finished), indent=2), encoding='utf-8')
        rete(work, work / 'trial.nq', work / 'card.json', work / target.name)
        published = [target.name]
        for pipeline in PIPELINES:
            published.append(native_name(finished, pipeline))
            native_archive(run / pipeline, work / published[-1])
        target.parent.mkdir(parents=True, exist_ok=True)
        for name in published:
            shutil.move(work / name, target.parent / name)
    for earlier in target.parent.iterdir():
        if earlier.name not in published:
            earlier.unlink()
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
