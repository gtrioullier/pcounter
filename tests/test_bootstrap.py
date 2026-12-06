import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pcounter.bootstrap import build_container
from pcounter.infrastructure.paths import default_db_path


class DefaultDatabaseFlagTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        patcher = mock.patch.dict(os.environ, {"PCOUNTER_HOME": str(self.home)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_no_path_means_default(self):
        self.assertTrue(build_container().is_default_database)

    def test_explicit_other_file_is_not_default(self):
        container = build_container(self.home / "trabajo.db")
        self.assertFalse(container.is_default_database)
        self.assertEqual(container.database.name, "trabajo")

    def test_explicit_path_to_the_default_file_still_counts_as_default(self):
        self.assertTrue(build_container(default_db_path()).is_default_database)
        self.assertTrue(build_container(self.home / "sub" / ".." / "pcounter.db").is_default_database)  # misma ruta


if __name__ == "__main__":
    unittest.main()
