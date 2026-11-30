"""Contract checks for the Luma app declaration, packaging and local skills."""

import json
import os
import sys
import tempfile
import tomllib
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

try:
    import yaml
except ImportError:  # pragma: no cover - PyYAML is present in the check runtime
    yaml = None

ROOT = Path(__file__).resolve().parent.parent


class ContractTests(unittest.TestCase):
    def test_app_declaration_matches_the_running_app(self):
        contract = tomllib.loads((ROOT / "luma-app.toml").read_text(encoding="utf-8"))
        self.assertEqual(contract["schema_version"], "0.2")
        self.assertEqual(contract["application"]["id"], "io.github.kikaraage.Spitch")
        self.assertEqual(contract["application"]["entrypoint"], "src/main.py")
        self.assertEqual(contract["responsive"]["test_widths"], [360, 500, 1024])
        for key in ("flatpak_manifest", "appstream_metadata", "desktop_file", "icon"):
            self.assertTrue((ROOT / contract["distribution"][key]).is_file(), key)

    def test_flatpak_manifest_uses_the_same_id_and_pinned_sdk(self):
        manifest = json.loads((ROOT / "flatpak/io.github.kikaraage.Spitch.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["id"], "io.github.kikaraage.Spitch")
        self.assertEqual(manifest["runtime"], "org.projectluma.Platform")
        self.assertEqual(manifest["runtime-version"], "44")
        self.assertEqual(manifest["sdk"], "org.projectluma.Sdk")
        self.assertEqual(manifest["command"], "run")
        alternate = (ROOT / "flatpak" / "io.github.kikaraage.Spitch.yaml").read_text(encoding="utf-8")
        self.assertIn("command: run", alternate)
        self.assertIn("install -Dm755 run /app/bin/run", alternate)
        self.assertTrue(manifest["finish-args"])

    def test_json_and_yaml_manifests_are_in_sync(self):
        if yaml is None:
            self.skipTest("PyYAML is not available")
        manifest = json.loads(
            (ROOT / "flatpak/io.github.kikaraage.Spitch.json").read_text(encoding="utf-8")
        )
        alternate = yaml.safe_load(
            (ROOT / "flatpak/io.github.kikaraage.Spitch.yaml").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["id"], alternate["app-id"])
        for key in ("runtime", "runtime-version", "sdk", "command",
                    "finish-args", "modules"):
            self.assertEqual(manifest[key], alternate[key], key)

    def test_finish_args_match_juno_without_host_access(self):
        manifest = json.loads(
            (ROOT / "flatpak/io.github.kikaraage.Spitch.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            set(manifest["finish-args"]),
            {
                "--share=ipc",
                "--socket=wayland",
                "--socket=fallback-x11",
                "--device=dri",
                "--socket=pulseaudio",
                "--share=network",
            },
        )
        for arg in manifest["finish-args"]:
            self.assertFalse(arg.startswith("--talk-name"), arg)
            self.assertFalse(arg.startswith("--filesystem"), arg)

    def test_manifest_stamps_then_installs_every_file_it_runs(self):
        manifest = json.loads(
            (ROOT / "flatpak/io.github.kikaraage.Spitch.json").read_text(encoding="utf-8")
        )
        sherpa = next(m for m in manifest["modules"] if m["name"] == "sherpa-onnx")
        install = next(c for c in sherpa["build-commands"] if "pip install" in c)
        self.assertIn("--no-index", install)
        self.assertIn("--find-links=.", install)
        self.assertIn("sherpa-onnx==2.0.3", install)
        self.assertIn("sherpa-onnx-core==2.0.3", install)
        self.assertEqual(len(sherpa["sources"]), 2)
        for source in sherpa["sources"]:
            self.assertEqual(source["type"], "file")
            self.assertEqual(len(source["sha256"]), 64)
            self.assertTrue(source["url"].startswith("https://files.pythonhosted.org/"))
        app_module = next(m for m in manifest["modules"] if m["name"] == "application")
        commands = app_module["build-commands"]
        stamp_at = commands.index("python3 tools/write_build_info.py")
        self.assertEqual(stamp_at, 0)
        run_at = commands.index("install -Dm755 run /app/bin/run")
        self.assertLess(stamp_at, run_at)
        joined = "\n".join(commands)
        for needle in (
            "install -Dm644 tools/_build_info_generated.py /app/share/io.github.kikaraage.Spitch/_build_info_generated.py",
            "install -m644 src/*.py /app/share/io.github.kikaraage.Spitch/src/",
            "install -m644 game/*.py /app/share/io.github.kikaraage.Spitch/game/",
            "install -m644 data/sentences/*.toml /app/share/io.github.kikaraage.Spitch/data/sentences/",
            "install -Dm644 data/io.github.kikaraage.Spitch.desktop /app/share/applications/io.github.kikaraage.Spitch.desktop",
            "install -Dm644 data/io.github.kikaraage.Spitch.metainfo.xml /app/share/metainfo/io.github.kikaraage.Spitch.metainfo.xml",
            "install -Dm644 data/io.github.kikaraage.Spitch.svg /app/share/icons/hicolor/scalable/apps/io.github.kikaraage.Spitch.svg",
        ):
            self.assertIn(needle, joined)

    def test_launcher_matches_the_manifest_layout(self):
        launcher = (ROOT / "run").read_text(encoding="utf-8")
        self.assertIn('python3 "$app_dir/tools/write_build_info.py" "$app_dir"', launcher)
        self.assertIn('if [ -f "$app_dir/src/main.py" ]; then', launcher)
        self.assertIn('exec python3 /app/share/io.github.kikaraage.Spitch/src/main.py "$@"', launcher)
        self.assertIn("/app/share/io.github.kikaraage.Spitch/game", launcher)
        self.assertIn("/app/lib/spitch-deps", launcher)

    def test_build_stamp_is_reproducible_and_honest(self):
        sys.path.insert(0, str(ROOT / "tools"))
        try:
            from write_build_info import UNKNOWN, main
        finally:
            sys.path.pop(0)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(main(root), 0)
            values = {}
            exec((root / "tools/_build_info_generated.py").read_text(encoding="utf-8"), values)
            self.assertEqual(values["BUILD_COMMIT"], UNKNOWN)
            datetime.strptime(values["BUILD_TIMESTAMP"], "%Y-%m-%dT%H:%M:%SZ")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.dict(os.environ, {"SOURCE_DATE_EPOCH": "1767225600"}):
                main(root)
            values = {}
            exec((root / "tools/_build_info_generated.py").read_text(encoding="utf-8"), values)
            self.assertEqual(values["BUILD_TIMESTAMP"], "2026-01-01T00:00:00Z")

    def test_native_evidence_is_never_faked(self):
        evidence = json.loads(
            (ROOT / "verification/luma-native-evidence.json").read_text(encoding="utf-8")
        )
        self.assertEqual(evidence["application_id"], "io.github.kikaraage.Spitch")
        self.assertIsNone(evidence["tested_at"])
        self.assertIsNone(evidence["source_revision"])
        self.assertTrue(all(value is False for value in evidence["architectures"].values()))
        self.assertTrue(all(value is False for value in evidence["presentations"].values()))
        self.assertTrue(all(value is False for value in evidence["lanes"].values()))
        self.assertTrue(all(value is None for value in evidence["artifacts"].values()))

    def test_local_skills_have_a_trigger_and_a_verify_step(self):
        skills = sorted((ROOT / ".agents/skills").glob("*/SKILL.md"))
        self.assertGreaterEqual(len(skills), 8)
        for path in skills:
            with self.subTest(skill=path.parent.name):
                text = path.read_text(encoding="utf-8")
                self.assertTrue(text.startswith("---\n"))
                frontmatter, body = text.split("---\n", 2)[1], text.split("---\n", 2)[2]
                self.assertIn("name:", frontmatter)
                self.assertIn("Use when", frontmatter)
                self.assertIn("status:", frontmatter)
                self.assertTrue(
                    "**Trigger:**" in body or "## Trigger" in body,
                    f"{path.parent.name} has no Trigger section",
                )
                self.assertIn("## Verify", body)


if __name__ == "__main__":
    unittest.main(verbosity=2)
