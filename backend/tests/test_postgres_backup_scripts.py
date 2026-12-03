import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = BACKEND_DIR / "scripts"


class PostgreSQLBackupScriptTests(unittest.TestCase):
    def _fake_tool(self, directory, name, body):
        path = Path(directory) / name
        path.write_text("#!/usr/bin/env python3\n" + body, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return path

    def test_backup_writes_private_verified_archive_without_password_in_argv(self):
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = Path(directory) / "bin"
            backup_dir = Path(directory) / "backups"
            log = Path(directory) / "pg_dump.log"
            bin_dir.mkdir()
            self._fake_tool(
                bin_dir,
                "pg_dump",
                "import os, pathlib, sys, stat\n"
                "pathlib.Path(os.environ['PG_DUMP_LOG']).write_text(' '.join(sys.argv[1:]), encoding='utf-8')\n"
                "assert os.environ['PGPASSFILE']\n"
                "assert stat.S_IMODE(os.stat(os.environ['PGPASSFILE']).st_mode) == 0o600\n"
                "pgpass = pathlib.Path(os.environ['PGPASSFILE']).read_text(encoding='utf-8')\n"
                "assert pgpass.endswith('\\n')\n"
                "assert not pgpass.endswith('\\\\n')\n"
                "target = next(arg.split('=', 1)[1] for arg in sys.argv if arg.startswith('--file='))\n"
                "pathlib.Path(target).write_bytes(b'test-dump')\n",
            )
            self._fake_tool(
                bin_dir,
                "pg_restore",
                "import pathlib, sys\n"
                "assert '--list' in sys.argv\n"
                "assert pathlib.Path(sys.argv[-1]).is_file()\n",
            )
            env = os.environ.copy()
            env.update({
                "DATABASE_URL": "postgresql+psycopg://backup-user:secret@db.example.test/govconnect",
                "BACKUP_DIR": str(backup_dir),
                "PG_DUMP_LOG": str(log),
                "PATH": str(bin_dir) + os.pathsep + env.get("PATH", ""),
            })
            result = subprocess.run(
                ["bash", str(SCRIPTS_DIR / "backup_postgres.sh")],
                env=env, text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn("secret", log.read_text(encoding="utf-8"))
            self.assertIn("--dbname=postgresql://backup-user@db.example.test/govconnect", log.read_text(encoding="utf-8"))
            archives = list(backup_dir.glob("*.dump"))
            self.assertEqual(len(archives), 1)
            self.assertEqual(archives[0].read_bytes(), b"test-dump")
            self.assertEqual(stat.S_IMODE(archives[0].stat().st_mode), 0o600)
            self.assertEqual(list(backup_dir.glob("*.partial")), [])

    def _restore_environment(self, directory, bin_dir, archive, log, destructive=False):
        self._fake_tool(
            bin_dir,
            "pg_restore",
            "import os, sys\n"
            "open(os.environ['PG_RESTORE_LOG'], 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
            "if '--list' not in sys.argv:\n"
            " assert 'secret' in open(os.environ['PGPASSFILE']).read()\n",
        )
        env = os.environ.copy()
        env.update({
            "DATABASE_URL": "postgresql+psycopg://user:secret@db.example.test/govconnect",
            "BACKUP_FILE": str(archive),
            "PG_RESTORE_LOG": str(log),
            "PATH": str(bin_dir) + os.pathsep + env.get("PATH", ""),
        })
        if destructive:
            env["ALLOW_DESTRUCTIVE_RESTORE"] = "YES"
        return env

    def test_restore_refuses_without_destructive_opt_in(self):
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = Path(directory) / "bin"
            bin_dir.mkdir()
            log = Path(directory) / "restore.log"
            archive = Path(directory) / "backup.dump"
            archive.write_bytes(b"archive")
            env = self._restore_environment(directory, bin_dir, archive, log)
            result = subprocess.run(
                ["bash", str(SCRIPTS_DIR / "restore_postgres.sh")],
                env=env, text=True, capture_output=True, check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Refusing restore", result.stderr)
            self.assertEqual(log.read_text(encoding="utf-8").count("--list"), 1)

    def test_restore_requires_confirmation_and_uses_single_transaction(self):
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = Path(directory) / "bin"
            bin_dir.mkdir()
            log = Path(directory) / "restore.log"
            archive = Path(directory) / "backup.dump"
            archive.write_bytes(b"archive")
            env = self._restore_environment(directory, bin_dir, archive, log, destructive=True)
            result = subprocess.run(
                ["bash", str(SCRIPTS_DIR / "restore_postgres.sh")],
                env=env, input="RESTORE-GOVCONNECTX\n", text=True,
                capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            calls = log.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(calls), 2)
            self.assertIn("--single-transaction", calls[-1])
            self.assertIn("--clean", calls[-1])
            self.assertIn(str(archive), calls[-1])
            self.assertNotIn("secret", result.stdout)
            self.assertNotIn("secret", calls[-1])

    def test_restore_wrong_confirmation_cancels_without_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = Path(directory) / "bin"
            bin_dir.mkdir()
            log = Path(directory) / "restore.log"
            archive = Path(directory) / "backup.dump"
            archive.write_bytes(b"archive")
            env = self._restore_environment(directory, bin_dir, archive, log, destructive=True)
            result = subprocess.run(
                ["bash", str(SCRIPTS_DIR / "restore_postgres.sh")],
                env=env, input="no\n", text=True, capture_output=True, check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Restore cancelled", result.stdout)
            self.assertEqual(len(log.read_text(encoding="utf-8").splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
