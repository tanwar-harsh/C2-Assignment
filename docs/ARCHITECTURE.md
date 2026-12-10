# Architecture

How the Secure Knowledge Assistant works, end to end. For the reasons behind each choice see the [design](specs/2026-12-05-secure-knowledge-assistant-design.md) and the [decision log](DECISIONS.md).

## Components

One FastAPI process serves both interfaces. A pure-ASGI security middleware sits in front of everything except `/health`.

| Component | Module | Job |
| --- | --- | --- |
| Security middleware | `ska.api.middleware` | Reads `X-API-Key`, resolves a `Principal`, returns the uniform 401, audits failures, enforces the latency floor |
| `POST /ask` | `ska.api.routes` | Validates the question, runs the agent, maps errors, audits the call |
| MCP server | `ska.mcp_server.server` | Three tools at `/mcp/` (Streamable HTTP, stateless) and over stdio |
| Agent | `ska.agent` | LangGraph: route, retrieve, grade, rewrite, generate, verify, refuse |
| `KnowledgeService` | `ska.retrieval.service` | The only code that reads the index. Hybrid search, rerank, section fetch, source listing |
| `ChunkIndex` | `ska.retrieval.index` | Qdrant access. Every read carries the team and `is_latest` filter |
| Key store | `ska.auth.keys` | HMAC-SHA256 hashed keys in SQLite, `active`/`revoked` status |
| Audit logger | `ska.audit.logger` | JSON Lines, one record per call |
| Ingestion | `ska.ingestion` | Load, chunk, embed, rebuild the index |
| Demo console | `web/` (Next.js) | Persona switcher, ask, citations, sources, audit panel. Route handlers call `/ask` and `/mcp/` with seeded test keys read server-side |

**Console trust model.** The console adds no access control. The browser sends only a persona name; the server-side route handler picks the matching key and the API enforces everything. It has no login of its own and its audit view shows every team's queries, so it is a local demo tool: Compose binds it to `127.0.0.1:3000`. Do not expose it.

## Request flow: `POST /ask`

1. Middleware authenticates the key. No key, unknown key or revoked key gives the same 401 body. The principal (`key_id`, `team`) goes on the request state. A latency floor (`SKA_MIN_LATENCY_MS`, default 150 ms) delays every response.
2. The route validates the body (1 to 2,000 characters after stripping; otherwise 422).
3. The agent runs with the principal:
   - `route`: knowledge question or not. Non-knowledge goes to `refuse`.
   - `retrieve`: `KnowledgeService.search(principal, query)`.
   - `grade`: top rerank score must reach `SKA_RELEVANCE_THRESHOLD`, then the LLM judges relevance. If not relevant, `rewrite` once and retry; a second failure goes to `refuse`.
   - `generate`: the LLM returns an answer and the chunk IDs it used, from documents wrapped in delimiters.
   - `verify`: the answer must be marked answerable, cite at least one chunk, and every cited chunk must be one that was retrieved. Otherwise `refuse`.
   - `refuse`: the constant refusal text, no citations.
4. Citations are rendered from chunk metadata in code, never from model text.
5. The route audits `answered` or `refused`. If Ollama is down the route returns 503 `{"error": "unavailable", ...}` and audits `error`.

## Request flow: MCP tools

`/mcp/` goes through the same middleware, so the same key and the same audit apply. Each tool reads the principal from the request state and calls `KnowledgeService`:

| Tool | Calls | Outcome |
| --- | --- | --- |
| `search_knowledge(query, k)` | `service.search` | Ranked snippets (300 characters), `k` clamped to 1 to 10 |
| `get_document_section(doc_id, section_id)` | `service.get_section` | Full section text, or the uniform not-found error |
| `list_sources()` | `service.list_sources` | Latest version of each document the caller may see |

`mcp-stdio` (for Claude Desktop) authenticates `SKA_API_KEY` once at startup and serves that single principal.

## Access-control choke point

All index reads go through `KnowledgeService`, which builds the filter from `allowed_teams(principal.team)`:

| Team | Sees |
| --- | --- |
| `hr` | `hr`, `all` |
| `finance` | `finance`, `all` |
| `general` | `all` |
| anything else | nothing (fail closed) |

Rules that make this safe:

- The team comes only from the `Principal`, which comes only from the key. No request field, tool argument or sentence in a question can change it.
- `ChunkIndex` adds `team IN allowed AND is_latest == true` to every dense query, scroll and point lookup. BM25 runs over chunks already fetched under that filter.
- `_check` asserts every chunk handed back is allowed. A violation is a bug and raises; it is never silently dropped.
- `get_section` collapses missing, restricted, superseded and malformed IDs into one `NotFoundError`, rendered as the same body and status. IDs over 200 characters are rejected the same way.
- The refusal text and not-found body are constants (`ska.constants`), and the latency floor hides timing differences.

## Data model of a chunk

| Field | Meaning |
| --- | --- |
| `chunk_id` | `{doc_id}@{version}#{section_id}`, unique |
| `doc_id`, `title`, `version`, `date`, `status` | From the document front matter |
| `team` | `hr`, `finance` or `all`. Drives access control |
| `is_latest` | True only for the newest version of a `doc_id` |
| `section_id` | Slug of a `##` heading, or `5.3` for handbook subsections |
| `section_title`, `chapter` | Heading text; the parent `##` heading for handbook subsections |
| `text` | Section body |

The embedded text is `title > chapter > section_title` plus the body, so a short subsection keeps its chapter context (D-014). Team, `is_latest` and ID fields have payload indexes.

## Ingestion flow

`python -m ska.cli ingest`: load every Markdown file under `data/corpus/` that has front matter (a malformed file aborts before the index is touched) -> compute the latest version per `doc_id` -> chunk (`section` strategy by default) -> embed with `nomic-embed-text` in batches -> rebuild the collection. `eval/` is never read. In Compose the `init` service runs ingest and `seed-keys` once before `api` starts.

## Retrieval

Dense search (Qdrant) and BM25 each return 20 candidates, fused with reciprocal rank fusion. A cross-encoder (`ms-marco-MiniLM-L-6-v2`, D-015) reranks the fused list and scores are squashed to 0 to 1 with a sigmoid. The top `k` (default 5) are returned.

## Threat model

| Attack | Control that stops it |
| --- | --- |
| A1 Cross-team search | Team filter inside every query; restricted chunks are never retrieved, so they cannot appear in snippets, titles, IDs or the audit log |
| A2 ID guessing | `get_section` returns one `NotFoundError` for missing and restricted IDs; same body, same status, latency floor evens out timing |
| A3 Identity claim | Team comes from the key. The question text is never used for authorization |
| A4 Prompt injection in a document | The injected text can only be read by callers who may see that document, and it has no authority: access is enforced in code outside the model. Documents are delimited in the prompt, and `verify` rejects citations to chunks that were not retrieved |
| A5 Missing key | Middleware returns 401 before any route or tool runs |
| A6 Wrong or revoked key | Hash lookup plus status check gives the same 401 body as a missing key |

Other controls: keys are stored as peppered HMAC hashes and compared in constant time; the audit log never holds raw keys or document text, only the query and permitted `doc_id`s; the 503 body carries no stack trace.
