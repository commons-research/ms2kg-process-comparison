import tempfile
import unittest
from pathlib import Path

from legacy_enpkg.reuse_sirius import reuse


SAMPLE = 'VGF151_E05'
POSITIVE = Path('data/output/individual_analysis') / SAMPLE / 'pos'


def trial(root, spectra):
    positive = root / POSITIVE
    positive.mkdir(parents=True)
    (positive / f'{SAMPLE}_sirius_pos.mgf').write_bytes(spectra)
    return root


class ReuseSiriusTest(unittest.TestCase):
    def test_identical_sirius_input_copies_the_earlier_workspace_and_records_it(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            earlier = trial(root / 'earlier-run' / 'enpkg' / 'enpkg', b'BEGIN IONS\nEND IONS\n')
            workspace = earlier / POSITIVE / f'{SAMPLE}_WORKSPACE_SIRIUS'
            (workspace / 'compound').mkdir(parents=True)
            (workspace / 'structure_identifications.tsv').write_text('mappingFeatureId\n440\n')
            (earlier / POSITIVE / f'{SAMPLE}_WORKSPACE_SIRIUS.sirius').write_bytes(b'project')
            current = trial(root / 'current', b'BEGIN IONS\nEND IONS\n')
            record = root / 'reused-outputs.tsv'
            reuse(root / 'earlier-run', current, SAMPLE, record)
            copied = current / POSITIVE / f'{SAMPLE}_WORKSPACE_SIRIUS'
            self.assertEqual((copied / 'structure_identifications.tsv').read_text(), 'mappingFeatureId\n440\n')
            self.assertTrue((copied / 'compound').is_dir())
            self.assertEqual((current / POSITIVE / f'{SAMPLE}_WORKSPACE_SIRIUS.sirius').read_bytes(), b'project')
            stage, source, digest = record.read_text().rstrip('\n').split('\t')
            self.assertEqual((stage, source), ('07_workflow_annotate_sirius', str(root / 'earlier-run')))
            self.assertRegex(digest, '^[0-9a-f]{64}$')

    def test_different_sirius_input_copies_nothing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            earlier = trial(root / 'earlier-run' / 'enpkg' / 'enpkg', b'BEGIN IONS\nPEPMASS=300.1\nEND IONS\n')
            (earlier / POSITIVE / f'{SAMPLE}_WORKSPACE_SIRIUS').mkdir()
            current = trial(root / 'current', b'BEGIN IONS\nPEPMASS=300.2\nEND IONS\n')
            record = root / 'reused-outputs.tsv'
            with self.assertRaisesRegex(ValueError, 'SIRIUS input differs'):
                reuse(root / 'earlier-run', current, SAMPLE, record)
            self.assertFalse((current / POSITIVE / f'{SAMPLE}_WORKSPACE_SIRIUS').exists())
            self.assertFalse(record.exists())


if __name__ == '__main__':
    unittest.main()
