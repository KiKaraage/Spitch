"""Compatibility wrapper for the old generator name.

The source of truth is tools/sentences_source/*.json; run
tools/generate_sentences.py (or this wrapper) to rewrite data/sentences/*.toml.
"""
from generate_sentences import main

if __name__ == "__main__":
    raise SystemExit(main())