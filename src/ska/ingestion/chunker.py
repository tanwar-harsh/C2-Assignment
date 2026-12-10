import re
from typing import Literal

from ska.models import Chunk, Document

_NUMBERED = re.compile(r"^### \d+\.\d+ ", re.MULTILINE)
_CHAPTER_NUM = re.compile(r"^(\d+)\.")


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _split(body: str, prefix: str) -> list[tuple[str, str]]:
    """Split on lines starting with `prefix` (e.g. '## '), returning (heading, text)."""
    parts: list[tuple[str, list[str]]] = []
    for line in body.splitlines():
        if line.startswith(prefix):
            parts.append((line[len(prefix):].strip(), []))
        elif parts:
            parts[-1][1].append(line)
    return [(h, "\n".join(t).strip()) for h, t in parts]


def chunk_document(
    doc: Document,
    latest: dict[str, str],
    strategy: Literal["section", "chapter"] = "section",
) -> list[Chunk]:
    m = doc.meta
    is_latest = latest.get(m.doc_id) == m.version

    def make(section_id: str, section_title: str, chapter: str | None, text: str) -> Chunk:
        return Chunk(
            chunk_id=f"{m.doc_id}@{m.version}#{section_id}",
            doc_id=m.doc_id,
            title=m.title,
            team=m.team,
            date=m.date.isoformat(),
            version=m.version,
            status=m.status,
            is_latest=is_latest,
            section_id=section_id,
            section_title=section_title,
            chapter=chapter,
            text=text,
        )

    numbered = bool(_NUMBERED.search(doc.body))
    chunks: list[Chunk] = []
    for heading, text in _split(doc.body, "## "):
        if not numbered:
            chunks.append(make(slugify(heading), heading, None, text))
            continue
        cm = _CHAPTER_NUM.match(heading)
        chapter_id = cm.group(1) if cm else slugify(heading)
        if strategy == "chapter":
            chunks.append(make(chapter_id, heading, None, text))
            continue
        intro, *_ = re.split(r"^### ", text, maxsplit=1, flags=re.MULTILINE)
        if _NUMBERED.search(text) and intro.strip():
            chunks.append(make(chapter_id, heading, None, intro.strip()))
        elif not _NUMBERED.search(text) and text:
            chunks.append(make(chapter_id, heading, None, text))
        for sub, sub_text in _split(text, "### "):
            sm = re.match(r"^(\d+\.\d+) ", sub)
            if sm:
                chunks.append(make(sm.group(1), sub, heading, sub_text))
    return chunks
