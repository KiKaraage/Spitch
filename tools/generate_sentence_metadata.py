"""Regenerate spellings/translations metadata in data/sentences/*.toml.

This is a dev-only, offline script. It applies the checked-in payload
tools/sentences_metadata_payload.json (produced by batch LLM calls) onto the
TOML files, preserving phrases/labels/round settings. No network, no extra
deps.

Usage:
  python tools/generate_sentence_metadata.py
  python tools/generate_sentence_metadata.py --check  # verify files match payload

The payload is the source of truth for reproducibility; the TOMLs are the
shipped artifact. Editing the TOMLs by hand and then re-running with --write-back
(to be added) is discouraged – keep changes in the payload if possible.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "sentences"
PAYLOAD = Path(__file__).resolve().parent / "sentences_metadata_payload.json"

LEVEL_ORDER = ["simple", "everyday", "careful", "formal", "advanced"]


def _fmt_list(arr: list[str]) -> str:
    lines = []
    for s in arr:
        esc = s.replace("\\", "\\\\").replace('"', '\\"')
        lines.append(f'  "{esc}",')
    return "[\n" + "\n".join(lines) + "\n]"


def _parse_header(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    if "[[levels]]" in text:
        return text.split("[[levels]]")[0].strip() + "\n\n"
    return text


def _load_levels_for_lang(code: str, raw_text: str):
    # returns list of dicts with id,label,description,phrases from existing file
    # we trust tomllib if available
    try:
        import tomllib
    except ModuleNotFoundError:
        import tomli as tomllib
    data = tomllib.loads(raw_text)
    return data["levels"]


def apply_payload(check: bool = False) -> int:
    if not PAYLOAD.is_file():
        print(f"Missing payload {PAYLOAD}", file=sys.stderr)
        return 1
    payload = json.loads(PAYLOAD.read_text(encoding="utf-8"))
    languages = payload.get("languages", {})
    errors = 0
    for code, meta in languages.items():
        toml_path = DATA_DIR / f"{code}.toml"
        if not toml_path.is_file():
            print(f"Skip {code}: no TOML", file=sys.stderr)
            continue
        original = toml_path.read_text(encoding="utf-8")
        # header = up to first [[levels]]
        header = original.split("[[levels]]")[0].rstrip() + "\n\n"
        # parse id/label/description/phrases
        try:
            import tomllib
        except ModuleNotFoundError:
            import tomli as tomllib
        parsed = tomllib.loads(original)
        infos = parsed["levels"]
        lvls_meta = meta.get("levels", [])
        if len(lvls_meta) != len(infos):
            print(f"{code}: level count mismatch", file=sys.stderr)
            errors += 1
            continue
        out = header
        for li, info in enumerate(infos):
            phrases = info["phrases"]
            spellings = lvls_meta[li].get("spellings", [])
            translations = lvls_meta[li].get("translations", [])
            if len(spellings) != len(phrases) or len(translations) != len(phrases):
                print(f"{code} level {info['id']}: length mismatch", file=sys.stderr)
                errors += 1
            out += "[[levels]]\n"
            out += f'id = "{info["id"]}"\n'
            out += f'label = "{info["label"]}"\n'
            out += f'description = "{info["description"]}"\n'
            out += f"phrases = {_fmt_list(phrases)}\n"
            out += f"spellings = {_fmt_list(spellings)}\n"
            out += f"translations = {{ en = {_fmt_list(translations)} }}\n"
            if li < len(infos) - 1:
                out += "\n"
        if check:
            existing = toml_path.read_text(encoding="utf-8")
            if existing != out:
                print(f"{code}: would change", file=sys.stderr)
                errors += 1
        else:
            toml_path.write_text(out, encoding="utf-8")
            print(f"Wrote {toml_path}")
    return errors


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="check if files match payload without writing")
    args = ap.parse_args()
    rc = apply_payload(check=args.check)
    if args.check and rc:
        print(f"{rc} mismatches", file=sys.stderr)
        sys.exit(1)
    if not args.check and rc:
        print(f"{rc} errors but files written where possible", file=sys.stderr)


if __name__ == "__main__":
    main()
