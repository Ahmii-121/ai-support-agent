"""Ingest help-doc Markdown files into the vector store.

Chunking is heading-aware: each ``##`` section becomes a chunk (further split
if very long), which keeps retrieved context self-contained and citable.
"""

from __future__ import annotations

import re
from pathlib import Path

import anyio
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Document
from app.embeddings import get_embedder
from app.logging import get_logger

log = get_logger(__name__)

DOCS_DIR = Path(__file__).parent / "docs"
_MAX_CHARS = 1200


def _split_sections(markdown: str) -> list[tuple[str, str]]:
    """Return (heading, body) pairs from a Markdown document."""
    lines = markdown.splitlines()
    title = "Untitled"
    sections: list[tuple[str, list[str]]] = []
    current_heading = title
    current_body: list[str] = []

    for line in lines:
        if line.startswith("# "):
            title = line[2:].strip()
            current_heading = title
        elif line.startswith("## "):
            if current_body:
                sections.append((current_heading, current_body))
            current_heading = line[3:].strip()
            current_body = []
        else:
            current_body.append(line)
    if current_body:
        sections.append((current_heading, current_body))

    chunks: list[tuple[str, str]] = []
    for heading, body_lines in sections:
        body = "\n".join(body_lines).strip()
        if not body:
            continue
        full_heading = heading if heading == title else f"{title} — {heading}"
        for piece in _hard_wrap(body):
            chunks.append((full_heading, piece))
    return chunks


def _hard_wrap(text: str) -> list[str]:
    if len(text) <= _MAX_CHARS:
        return [text]
    paragraphs = re.split(r"\n\s*\n", text)
    out: list[str] = []
    buf = ""
    for para in paragraphs:
        if len(buf) + len(para) + 2 > _MAX_CHARS and buf:
            out.append(buf.strip())
            buf = ""
        buf += para + "\n\n"
    if buf.strip():
        out.append(buf.strip())
    return out


async def ingest_help_docs(session: AsyncSession, docs_dir: Path | None = None) -> int:
    """(Re)build the document index from Markdown files. Returns chunk count."""
    docs_dir = docs_dir or DOCS_DIR
    files = sorted(docs_dir.glob("*.md"))
    if not files:
        log.warning("no_help_docs_found", dir=str(docs_dir))
        return 0

    embedder = get_embedder()
    all_chunks: list[tuple[str, str, str]] = []  # (source, title, content)
    for path in files:
        text = path.read_text(encoding="utf-8")
        for heading, body in _split_sections(text):
            all_chunks.append((path.name, heading, body))

    if not all_chunks:
        return 0

    contents = [c[2] for c in all_chunks]
    embeddings = await anyio.to_thread.run_sync(embedder.embed_documents, contents)

    # Replace the index atomically within the caller's transaction.
    await session.execute(delete(Document))
    for (source, title, content), embedding in zip(all_chunks, embeddings, strict=True):
        session.add(
            Document(
                source=source,
                title=title,
                content=content,
                chunk_index=0,
                embedding=embedding,
            )
        )
    await session.flush()
    log.info("ingested_help_docs", files=len(files), chunks=len(all_chunks))
    return len(all_chunks)
