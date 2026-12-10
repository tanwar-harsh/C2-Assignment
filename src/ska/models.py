import datetime
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Principal:
    key_id: str
    team: str


@dataclass(frozen=True)
class DocMeta:
    doc_id: str
    title: str
    team: str
    date: datetime.date
    version: str
    status: str


@dataclass(frozen=True)
class Document:
    meta: DocMeta
    body: str
    path: Path


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    doc_id: str
    title: str
    team: str
    date: str
    version: str
    status: str
    is_latest: bool
    section_id: str
    section_title: str
    chapter: str | None
    text: str

    @property
    def embed_text(self) -> str:
        parts = [self.title]
        if self.chapter:
            parts.append(self.chapter)
        parts.append(self.section_title)
        return " > ".join(parts) + "\n" + self.text


@dataclass(frozen=True)
class SearchHit:
    chunk: Chunk
    score: float


@dataclass(frozen=True)
class SourceInfo:
    doc_id: str
    title: str
    team: str
    version: str
    date: str


@dataclass(frozen=True)
class Citation:
    doc_id: str
    title: str
    version: str
    section_id: str
    section_title: str
