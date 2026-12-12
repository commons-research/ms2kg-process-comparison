"""Copy an earlier ENPKG trial's SIRIUS outputs when SIRIUS received byte-identical input."""

import argparse
import hashlib
import shutil
from pathlib import Path

STAGE = '07_workflow_annotate_sirius'


def reuse(source_run, trial, sample, record):
    """Copy the SIRIUS workspace of source_run into trial and append the reuse to record."""
    positive = Path('data/output/individual_analysis') / sample / 'pos'
    source = source_run / 'enpkg' / 'enpkg' / positive
    target = trial / positive
    spectra = f'{sample}_sirius_pos.mgf'
    current = (target / spectra).read_bytes()
    if (source / spectra).read_bytes() != current:
        raise ValueError(f'SIRIUS input differs between {source_run} and this trial. Rerun SIRIUS instead.')
    workspace = f'{sample}_WORKSPACE_SIRIUS'
    shutil.copytree(source / workspace, target / workspace)
    shutil.copy2(source / f'{workspace}.sirius', target / f'{workspace}.sirius')
    with record.open('a', encoding='utf-8') as stream:
        stream.write(f'{STAGE}\t{source_run}\t{hashlib.sha256(current).hexdigest()}\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_run', type=Path, help='earlier comparison run directory')
    parser.add_argument('trial', type=Path, help='current ENPKG trial directory')
    parser.add_argument('sample', help='sample whose SIRIUS outputs are copied')
    parser.add_argument('record', type=Path, help='file listing the reused outputs of the trial')
    arguments = parser.parse_args()
    try:
        reuse(arguments.source_run, arguments.trial, arguments.sample, arguments.record)
    except (OSError, ValueError) as error:
        parser.exit(1, f'SIRIUS reuse failed: {error}\n')
