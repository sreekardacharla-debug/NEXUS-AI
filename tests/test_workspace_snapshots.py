import tempfile
import unittest
from pathlib import Path
from app.main import _workspace_manifest


class WorkspaceSnapshotTests(unittest.TestCase):
    def test_manifest_captures_text_and_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'src').mkdir()
            (root / 'src' / 'main.py').write_text('print("safe")\n', encoding='utf-8')
            manifest, total = _workspace_manifest(root)
            self.assertIn('src/main.py', manifest)
            self.assertEqual(manifest['src/main.py']['size'], total)
            self.assertEqual(len(manifest['src/main.py']['sha256']), 64)

    def test_manifest_excludes_secrets_and_dependency_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / '.env').write_text('TOKEN=secret', encoding='utf-8')
            (root / 'config.json').write_text('{"ok":true}', encoding='utf-8')
            (root / 'node_modules').mkdir()
            (root / 'node_modules' / 'pkg.js').write_text('ignored', encoding='utf-8')
            manifest, _ = _workspace_manifest(root)
            self.assertEqual(set(manifest), {'config.json'})

    def test_manifest_skips_binary_and_oversized_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'image.bin').write_bytes(b'\xff\xfe')
            (root / 'large.txt').write_text('x' * 256001, encoding='utf-8')
            manifest, total = _workspace_manifest(root)
            self.assertEqual(manifest, {})
            self.assertEqual(total, 0)


if __name__ == '__main__':
    unittest.main()
