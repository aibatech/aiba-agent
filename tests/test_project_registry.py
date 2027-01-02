"""Unit tests for project_registry.py."""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from project_registry import (
    PathBoundaryError,
    ProjectNotFoundError,
    ProjectRegistry,
    ProjectRegistryError,
    RawCwdRejectedError,
    default_registry_path,
    reject_raw_cwd,
)


class TestProjectRegistry(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.data_dir = self.tmp_dir / "aiba_data"
        self.project_root = self.tmp_dir / "my_project"
        self.project_root.mkdir()
        self.outside_dir = self.tmp_dir / "outside"
        self.outside_dir.mkdir()
        (self.outside_dir / "secret.txt").write_text("top-secret", encoding="utf-8")
        (self.project_root / "src").mkdir()
        (self.project_root / "src" / "app.py").write_text("print('hi')\n", encoding="utf-8")
        self.registry = ProjectRegistry(self.data_dir / "projects.json")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_default_registry_path_uses_aiba_data_dir(self) -> None:
        with patch.dict(os.environ, {"AIBA_DATA_DIR": str(self.data_dir)}, clear=False):
            self.assertEqual(default_registry_path(), self.data_dir / "projects.json")

    def test_register_lookup_list_unregister_and_reload(self) -> None:
        entry = self.registry.register("proj-alpha", self.project_root, label="Alpha")
        self.assertEqual(entry.project_id, "proj-alpha")
        self.assertEqual(entry.root_path, str(self.project_root.resolve(strict=True)))
        self.assertEqual(entry.label, "Alpha")

        # Persisted JSON contains no secrets and survives reload
        raw = json.loads((self.data_dir / "projects.json").read_text(encoding="utf-8"))
        self.assertEqual(raw["schemaVersion"], 1)
        self.assertIn("proj-alpha", raw["projects"])
        self.assertEqual(
            set(raw["projects"]["proj-alpha"].keys()),
            {"projectId", "rootPath", "label", "createdAt", "updatedAt"},
        )

        reloaded = ProjectRegistry(self.data_dir / "projects.json")
        self.assertEqual(reloaded.get("proj-alpha").root_path, entry.root_path)
        self.assertEqual([p.project_id for p in reloaded.list_projects()], ["proj-alpha"])

        # Overwrite guard
        with self.assertRaises(ProjectRegistryError):
            reloaded.register("proj-alpha", self.project_root)

        self.assertTrue(reloaded.unregister("proj-alpha"))
        self.assertFalse(reloaded.unregister("proj-alpha"))
        with self.assertRaises(ProjectNotFoundError):
            reloaded.get("proj-alpha")

    def test_register_rejects_missing_or_invalid_root_and_id(self) -> None:
        missing = self.tmp_dir / "does_not_exist"
        with self.assertRaises(ProjectRegistryError):
            self.registry.register("proj-missing", missing)

        file_path = self.project_root / "src" / "app.py"
        with self.assertRaises(ProjectRegistryError):
            self.registry.register("proj-file", file_path)

        with self.assertRaises(ProjectRegistryError):
            self.registry.register("../bad-id", self.project_root)

    def test_reject_raw_cwd_upfront(self) -> None:
        self.registry.register("proj-alpha", self.project_root)

        with self.assertRaises(RawCwdRejectedError) as ctx:
            self.registry.resolve_worker_root(cwd=str(self.project_root))
        self.assertIn("projectId", str(ctx.exception))

        # Even if both projectId and cwd are provided, raw cwd is rejected
        with self.assertRaises(RawCwdRejectedError):
            self.registry.resolve_worker_root(project_id="proj-alpha", cwd=self.outside_dir)

        with self.assertRaises(RawCwdRejectedError):
            reject_raw_cwd({"project_id": "proj-alpha", "cwd": "/tmp"})

        # None is allowed
        reject_raw_cwd({"project_id": "proj-alpha", "cwd": None})

        # Valid projectId resolves to canonical root
        resolved = self.registry.resolve_worker_root(project_id="proj-alpha")
        self.assertEqual(resolved, self.project_root.resolve(strict=True))

    def test_relative_path_allows_in_root_and_blocks_traversal_and_symlinks(self) -> None:
        self.registry.register("proj-alpha", self.project_root)

        safe = self.registry.resolve_relative_path("proj-alpha", "src/app.py", must_exist=True)
        self.assertEqual(safe, (self.project_root / "src" / "app.py").resolve(strict=True))

        # Traversal escaping root
        with self.assertRaises(PathBoundaryError):
            self.registry.resolve_relative_path("proj-alpha", "../outside/secret.txt")

        # Absolute path rejected
        with self.assertRaises(PathBoundaryError):
            self.registry.resolve_relative_path("proj-alpha", str(self.outside_dir / "secret.txt"))

        # Null byte rejected
        with self.assertRaises(PathBoundaryError):
            self.registry.resolve_relative_path("proj-alpha", "src/app.py\x00.txt")

        # Symlink escaping root rejected
        escape_link = self.project_root / "escape_link"
        escape_link.symlink_to(self.outside_dir)
        with self.assertRaises(PathBoundaryError):
            self.registry.resolve_relative_path("proj-alpha", "escape_link/secret.txt")

        # Symlink staying inside root is allowed
        internal_link = self.project_root / "app_link.py"
        internal_link.symlink_to(self.project_root / "src" / "app.py")
        resolved_link = self.registry.resolve_relative_path("proj-alpha", "app_link.py", must_exist=True)
        self.assertEqual(resolved_link, (self.project_root / "src" / "app.py").resolve(strict=True))


if __name__ == "__main__":
    unittest.main()
