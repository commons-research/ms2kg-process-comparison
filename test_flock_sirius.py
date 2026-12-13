import tempfile
import unittest
from pathlib import Path

from flock.sirius import biological_spectra, submitted_features


METADATA = 'sample_id\tsample_type\tsource_taxon\tsample_filename_pos\tsample_filename_neg\n' \
           'VGF151_E05\tsample\tDatura stramonium\tVGF151_E05_pos.mzXML\tVGF151_E05_neg.mzXML\n' \
           'VGF138_A01\tqc\t\tVGF138_A01_pos.mzXML\tVGF138_A01_neg.mzXML\n' \
           'VGF140_H12\tblank\t\tVGF140_H12_pos.mzXML\tVGF140_H12_neg.mzXML\n'


class FlockSiriusTest(unittest.TestCase):
    def test_only_positive_spectra_of_biological_samples_are_submitted_with_their_taxon(self):
        with tempfile.TemporaryDirectory() as directory:
            job = Path(directory)
            (job / 'metadata.tsv').write_text(METADATA, encoding='utf-8')
            (job / 'picoto').mkdir()
            for stem in ('VGF151_E05_pos', 'VGF151_E05_neg', 'VGF138_A01_pos', 'VGF140_H12_pos'):
                (job / 'picoto' / f'{stem}_sirius.mgf').write_text('BEGIN IONS\nEND IONS\n', encoding='utf-8')
            self.assertEqual(biological_spectra(job / 'metadata.tsv', job / 'picoto'),
                             [(job / 'picoto/VGF151_E05_pos_sirius.mgf', 'VGF151_E05_pos', 'Datura stramonium')])

    def test_a_biological_sample_without_spectra_stops_the_branch(self):
        with tempfile.TemporaryDirectory() as directory:
            job = Path(directory)
            (job / 'metadata.tsv').write_text(METADATA, encoding='utf-8')
            (job / 'picoto').mkdir()
            with self.assertRaises(FileNotFoundError):
                biological_spectra(job / 'metadata.tsv', job / 'picoto')

    def test_each_feature_is_submitted_once_in_first_appearance_order(self):
        with tempfile.TemporaryDirectory() as directory:
            spectra = Path(directory) / 'spectra.mgf'
            spectra.write_text(''.join(f'BEGIN IONS\nFEATURE_ID={feature}\nMSLEVEL={level}\nEND IONS\n'
                                       for feature, level in [('1', 1), ('1', 2), ('10', 1), ('10', 2), ('2', 2)]), encoding='utf-8')
            self.assertEqual(submitted_features(spectra), ['1', '10', '2'])


if __name__ == '__main__':
    unittest.main()
