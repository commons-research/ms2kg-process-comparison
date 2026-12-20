"""Run SIRIUS on Flock's paired spectra and order its candidates with LOTUS occurrences."""

import argparse
import csv
import json
import shutil
import subprocess
from pathlib import Path

# ENPKG's SIRIUS settings at the pinned revision. The spectra still differ, since each pipeline detects its own features and Picoto adds ion forms.
DATABASES = ('METACYC,BloodExposome,CHEBI,COCONUT,FooDB,GNPS,HMDB,HSDB,KEGG,KNAPSACK,LOTUS,LIPIDMAPS,MACONDA,MESH,MiMeDB,'
             'NORMAN,PLANTCYC,PUBCHEMANNOTATIONBIO,PUBCHEMANNOTATIONDRUG,PUBCHEMANNOTATIONFOOD,PUBCHEMANNOTATIONSAFETYANDTOXIC,'
             'SUPERNATURAL,TeroMol,YMDB')
SETTINGS = ('--maxmz', '2500', 'config', '--AlgorithmProfile=orbitrap', '--MS2MassDeviation.allowedMassDeviation=5.0ppm',
            f'--SpectralSearchDB={DATABASES}', '--AdductSettings.fallback=[[M+H]+,[M+Na]+,[M+K]+,[M+H3N+H]+,[M-H2O+H]+]',
            '--FormulaSettings.enforced=H,C,N,O,P', '--IdentitySearchSettings.precursorDeviation=20.0ppm',
            '--FormulaSearchSettings.performBottomUpAboveMz=0', '--FormulaSearchDB=,', f'--StructureSearchDB={DATABASES}',
            'formulas', 'zodiac', 'fingerprints', 'classes', 'structures', 'write-summaries', '--full-summary')
LOTUS = 'references/230106_frozen_metadata.csv'


def biological_spectra(metadata, picoto):
    """Return the positive-mode SIRIUS spectra of every biological sample with its source taxon."""
    spectra = []
    with metadata.open(encoding='utf-8', newline='') as stream:
        for row in csv.DictReader(stream, delimiter='\t'):
            if row['sample_type'] != 'sample':
                continue
            stem = Path(row['sample_filename_pos']).stem
            path = picoto / f'{stem}_sirius.mgf'
            if not path.is_file():
                raise FileNotFoundError(f'Missing Picoto SIRIUS spectra {path}')
            spectra.append((path, stem, row['source_taxon']))
    return spectra


def submitted_features(spectra):
    features = {}
    with spectra.open(encoding='utf-8') as stream:
        for line in stream:
            if line.startswith('FEATURE_ID='):
                features.setdefault(line.removeprefix('FEATURE_ID=').strip(), None)
    return list(features)


def _toml(path, text):
    path.write_text(text, encoding='utf-8')
    return path.name


def run(job, sirius, matcher):
    subprocess.run([sirius, 'login', '--user-env=SIRIUS_USERNAME', '--password-env=SIRIUS_PASSWORD'],
                   check=True, timeout=600, stdout=subprocess.DEVNULL)
    for spectra, stem, taxon in biological_spectra(job / 'canonical-input/metadata/metadata.tsv', job / 'picoto'):
        folder = job / 'sirius' / stem
        folder.mkdir(parents=True)
        features = submitted_features(spectra)
        (folder / 'submitted.tsv').write_text('\n'.join(['mappingFeatureId', *features]) + '\n', encoding='utf-8')
        (folder / 'source_taxa.tsv').write_text(
            '\n'.join(['mappingFeatureId\tsource_taxon', *(f'{feature}\t{taxon}' for feature in features)]) + '\n', encoding='utf-8')
        with (folder / 'sirius.log').open('xb') as log:
            subprocess.run([sirius, '-i', spectra, '--output', folder / 'workspace', *SETTINGS],
                           check=True, timeout=14400, stdout=log, stderr=subprocess.STDOUT)
        summary, = (folder / 'workspace').rglob('structure_identifications_all.tsv')
        shutil.copyfile(summary, folder / 'structure_identifications_all.tsv')
        imported = _toml(folder / 'import.toml', 'output_dir = "out"\n\n[[jobs]]\nname = "sirius"\n'
                         'submitted_features_tsv = "submitted.tsv"\nstructures_tsv = "structure_identifications_all.tsv"\n')
        subprocess.run([matcher, 'import-sirius', '--config', imported], cwd=folder, check=True, timeout=3600)
        ranked = _toml(folder / 'rank.toml', f'candidates_json = "out/sirius/candidates.json"\n'
                       f'lotus_csv = {json.dumps(str((job / LOTUS).resolve(strict=True)))}\n'
                       'source_taxa_tsv = "source_taxa.tsv"\noutput_json = "lotus_ranked.json"\n')
        subprocess.run([matcher, 'rank-sirius', '--config', ranked], cwd=folder, check=True, timeout=3600)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('job', type=Path, help='Flock job directory after mato run')
    parser.add_argument('--sirius', type=Path, required=True, help='SIRIUS 6 executable')
    parser.add_argument('--matcher', type=Path, required=True, help='spectral-matcher executable')
    arguments = parser.parse_args()
    try:
        run(arguments.job.resolve(strict=True), arguments.sirius.resolve(strict=True), arguments.matcher.resolve(strict=True))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f'Flock SIRIUS branch failed: {error}\n')
