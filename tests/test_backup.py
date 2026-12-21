"""orchestrate/backup.py against temp folders. The copy tests need rsync (the server has it)."""

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from orchestrate import backup


class BackupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.raw, self.dest, self.config = root / "raw", root / "drive" / "b", root / "config"
        for folder in (self.raw, self.dest, self.config):
            folder.mkdir(parents=True)
        (self.raw / backup.LOG).write_text("one\n")
        (self.raw / "a.json").write_text("a")

    def run_backup(self, mounted=True):
        with mock.patch("os.path.ismount", return_value=mounted):
            return backup.run(self.raw, self.dest, self.dest.parent, self.config)

    def test_refuses_when_the_drive_is_not_mounted(self):
        with self.assertRaisesRegex(RuntimeError, "isn't mounted"):
            self.run_backup(mounted=False)
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_refuses_a_missing_backup_folder_or_fetch_log(self):
        (self.raw / backup.LOG).unlink()
        with self.assertRaisesRegex(RuntimeError, "doesn't look right"):
            self.run_backup()
        self.dest.rmdir()
        with self.assertRaisesRegex(RuntimeError, "is missing"):
            self.run_backup()

    @unittest.skipUnless(shutil.which("rsync"), "needs rsync")
    def test_copies_new_files_keeps_deleted_ones_and_skips_temp_files(self):
        (self.raw / ".b.json.x.tmp").write_text("half")
        (self.config / "leagues.yml").write_text("leagues: []")
        self.run_backup()
        (self.raw / "a.json").unlink()
        (self.raw / "c.json").write_text("c")
        self.run_backup()
        self.assertEqual({p.name for p in (self.dest / "raw").iterdir()},
                         {backup.LOG, "a.json", "c.json"})
        self.assertTrue((self.dest / "config" / "leagues.yml").exists())

    @unittest.skipUnless(shutil.which("rsync"), "needs rsync")
    def test_copies_the_key_registry_files_but_not_the_database(self):
        db = self.raw.parent / "db"
        db.mkdir()
        (db / "registry_person.parquet").write_text("keys")
        (db / "howarddb.duckdb").write_text("db")
        self.run_backup()
        self.assertEqual({p.name for p in (self.dest / "registry").iterdir()},
                         {"registry_person.parquet"})

    @unittest.skipUnless(shutil.which("rsync"), "needs rsync")
    def test_a_shrunken_fetch_log_never_replaces_the_copy(self):
        self.run_backup()
        (self.raw / backup.LOG).write_text("")
        with self.assertRaisesRegex(RuntimeError, "smaller"):
            self.run_backup()
        self.assertEqual((self.dest / "raw" / backup.LOG).read_text(), "one\n")


if __name__ == "__main__":
    unittest.main()
