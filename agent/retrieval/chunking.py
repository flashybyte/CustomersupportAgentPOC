"""Chunking strategies — the upstream step before any retrieval scoring.

Two strategies, both pure functions over markdown:
- chunk_h2:    split on top-level H1 + each H2 subsection (semantic boundaries)
- chunk_fixed: split into fixed-size character windows with overlap (naive baseline)

The chunk_id schema is `{policy_stem}#{i}`. Strategy choice changes what `i`
indexes; tests assert the schemes are distinct.
"""
from __future__ import annotations

import re
from pathlib import Path

from agent.paths import POLICIES_DIR
from agent.retrieval.base import Chunk


def chunk_h2(text: str, doc_stem: str) -> list[Chunk]:
    """Split on `## ` headings. Section 0 is the H1 intro."""
    if not text.strip():
        return []
    title = text.splitlines()[0].lstrip("# ").strip()
    sections = re.split(r"\n## ", text)
    chunks: list[Chunk] = []
    for i, section in enumerate(sections):
        snippet = (section if i == 0 else "## " + section).strip()
        if not snippet:
            continue
        section_title = title if i == 0 else snippet.splitlines()[0].lstrip("# ").strip()
        chunks.append(
            Chunk(chunk_id=f"{doc_stem}#{i}", title=section_title, content=snippet)
        )
    return chunks


def chunk_fixed(text: str, doc_stem: str, size: int = 500, overlap: int = 50) -> list[Chunk]:
    """Naive fixed-size character chunking with overlap.

    Same chunk_id scheme so retrieval evals can swap strategies behind a single
    interface. `size` and `overlap` are in characters, not tokens — fine for a
    keyword-eval baseline; production would use a tokenizer.
    """
    text = text.strip()
    if not text:
        return []
    title = text.splitlines()[0].lstrip("# ").strip()
    chunks: list[Chunk] = []
    pos = 0
    idx = 0
    step = max(1, size - overlap)
    while pos < len(text):
        snippet = text[pos : pos + size].strip()
        if snippet:
            chunks.append(
                Chunk(chunk_id=f"{doc_stem}#{idx}", title=title, content=snippet)
            )
        idx += 1
        pos += step
    return chunks


def load_all_chunks_h2() -> list[Chunk]:
    """Load every policy file and chunk with chunk_h2. Stable order across calls."""
    out: list[Chunk] = []
    for md in sorted(POLICIES_DIR.glob("*.md")):
        out.extend(chunk_h2(md.read_text(), md.stem))
    return out


def load_all_chunks_fixed(size: int = 500, overlap: int = 50) -> list[Chunk]:
    out: list[Chunk] = []
    for md in sorted(POLICIES_DIR.glob("*.md")):
        out.extend(chunk_fixed(md.read_text(), md.stem, size=size, overlap=overlap))
    return out
