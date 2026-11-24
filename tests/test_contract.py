"""Contract checks for the Luma app declaration, packaging and local skills."""

import json
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class ContractTests(unittest.TestCase):
    def test_app_declaration_matches_the_running_app(self):
        contract = tomllib.loads((ROOT / "luma-app.toml").read_text(encoding="utf-8"))
        self.assertEqual(contract["schema_version"], "0.2")
        self.assertEqual(contract["application"]["id"], "com.spitch.Spitch")
        self.assertEqual(contract["application"]["entrypoint"], "src/main.py")
        self.assertEqual(contract["responsive"]["test_widths"], [360, 500, 1024])
        for key in ("flatpak_manifest", "appstream_metadata", "desktop_file", "icon"):
            self.assertTrue((ROOT / contract["distribution"][key]).is_file(), key)

    def test_flatpak_manifest_uses_the_same_id_and_pinned_sdk(self):
        manifest = json.loads((ROOT / "flatpak/com.spitch.Spitch.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["id"], "com.spitch.Spitch")
        self.assertEqual(manifest["runtime"], "org.projectluma.Platform")
        self.assertEqual(manifest["runtime-version"], "44")
        self.assertEqual(manifest["command"], "run")
        alternate = (ROOT / "flatpak" / "com.spitch.Spitch.yaml").read_text(encoding="utf-8")
        self.assertIn("command: run", alternate)
        self.assertIn("install -Dm755 run /app/bin/run", alternate)
        self.assertTrue(manifest["finish-args"])

    def test_native_evidence_is_never_faked(self):
        evidence = json.loads(
            (ROOT / "verification/luma-native-evidence.json").read_text(encoding="utf-8")
        )
        self.assertEqual(evidence["application_id"], "com.spitch.Spitch")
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
                self.assertIn("**Trigger:**", body)
                self.assertIn("## Verify", body)


if __name__ == "__main__":
    unittest.main(verbosity=2)
