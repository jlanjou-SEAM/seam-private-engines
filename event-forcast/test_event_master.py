import json
import tempfile
import unittest
from pathlib import Path
from build_event_master import build


class EventMasterTests(unittest.TestCase):
    def test_preserves_duplicates_binary_and_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'raw').mkdir()
            (root / 'manifests').mkdir()
            bodies = [b'{"features":[]}', b'{"features":[]}', b'\xff\x00\xfe']
            for i, body in enumerate(bodies):
                path = root / 'raw' / str(i)
                path.write_bytes(body)
                (root / 'manifests' / f'{i}.json').write_text(json.dumps({
                    'raw_path': str(path), 'retrieved_utc': '2026-11-28T00:00:00Z',
                    'request_url': f'https://example.test/{i}'}))
            master = build(root, root / 'master.json')
            self.assertEqual(master['entry_count'], 3)
            self.assertEqual([(root / e['raw_file']).read_bytes() for e in master['entries']], bodies)
            self.assertTrue(all('payload_base64' not in e for e in master['entries']))
            self.assertEqual(master['entries'][0]['payload_json'], {'features': []})
            self.assertNotIn('payload_text', master['entries'][2])
            self.assertEqual(master['entries'][1]['source_url'], 'https://example.test/1')

    def test_missing_provenance_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'raw').mkdir()
            (root / 'raw' / 'body').write_bytes(b'abc')
            with self.assertRaisesRegex(ValueError, 'no provenance'):
                build(root, root / 'master.json')


if __name__ == '__main__':
    unittest.main()
