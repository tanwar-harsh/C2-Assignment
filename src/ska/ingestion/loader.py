import datetime
import re
from pathlib import Path

import frontmatter

from ska.models import DocMeta, Document

REQUIRED = ("doc_id", "title", "team", "date", "version")


class CorpusError(Exception):
    pass


def _front_matter_version(text: str) -> str | None:
    """Raw version string, so YAML does not turn '2.10' into 2.1."""
    m = re.search(r"^version:\s*['\"]?([^'\"\s#]+)", text.split("\n---", 1)[0], re.MULTILINE)
    return m.group(1) if m else None


def load_documents(corpus_dir: Path) -> list[Document]:
    if "eval" in Path(corpus_dir).resolve().parts:
        raise CorpusError(f"{corpus_dir}: refusing to ingest from an eval directory")
    docs: list[Document] = []
    for path in sorted(Path(corpus_dir).rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        post = frontmatter.loads(text)
        if not post.metadata:
            continue
        for field in REQUIRED:
            if post.metadata.get(field) in (None, ""):
                raise CorpusError(f"{path}: missing field '{field}'")
        raw_date = post.metadata["date"]
        if isinstance(raw_date, datetime.datetime):
            raw_date = raw_date.date()
        if not isinstance(raw_date, datetime.date):
            try:
                raw_date = datetime.date.fromisoformat(str(raw_date))
            except ValueError as e:
                raise CorpusError(f"{path}: invalid date {raw_date!r}") from e
        version = _front_matter_version(text) or str(post.metadata["version"])
        meta = DocMeta(
            doc_id=str(post.metadata["doc_id"]),
            title=str(post.metadata["title"]),
            team=str(post.metadata["team"]),
            date=raw_date,
            version=version,
            status=str(post.metadata.get("status") or "current"),
        )
        docs.append(Document(meta=meta, body=post.content, path=path))
    return docs


def _version_key(v: str) -> tuple[int, ...]:
    return tuple(int(p) for p in v.split("."))


def latest_versions(docs: list[Document]) -> dict[str, str]:
    best: dict[str, str] = {}
    for d in docs:
        if d.meta.status != "current":
            continue
        cur = best.get(d.meta.doc_id)
        if cur is None or _version_key(d.meta.version) > _version_key(cur):
            best[d.meta.doc_id] = d.meta.version
    return best
