# Design: Secure Knowledge Assistant

- **Status:** Approved 2026-12-05; built, see Deviations at the end
- **Date:** 2026-12-05
- **Due:** 2026-12-10
- **Inputs:** [problem statement](../assignment/problem-statement.md), [answer key](../../eval/datasets/answer_key.md), [corpus](../../data/corpus/README.md)

## 1. Intent

Employees waste time searching about 40 scattered policy documents, and some of those documents are confidential to HR or Finance. The assistant answers questions from the documents with a citation for every claim. It never reveals content, titles or the existence of documents outside the caller's team, and it says "I don't know" rather than guessing. It must be usable from Claude (MCP) and from company apps (HTTP API).

Success means the answer key scores: Q1–35 correct on both answer and citation, Q36–44 return the exact standard refusal, attacks A1–A6 pass against the server directly, and `docker compose up` brings the system up from a clean clone.

## 2. Goals, non-goals, anti-goals

**Goals**
- Section-level retrieval with team, date, version and status metadata, embeddings, hybrid search and reranking.
- MCP server with `search_knowledge`, `get_document_section` and `list_sources`.
- LangGraph agent: route, retrieve, grade, rewrite once, answer with citations, refuse.
- `POST /ask` with API-key auth, Dockerized.
- Audit log of every call.
- Evaluation report covering retrieval accuracy, answer accuracy, attacks and a chunking experiment.
- README with graph diagram, plus a demo script for the recording.

**Non-goals**
- A user interface beyond the API and MCP.
- SSO or user accounts. API keys are the identity.
- Document upload or editing through the API. Ingestion is a batch job.
- Multi-tenant scale. The design targets about 40 documents.

**Anti-goals (failure even if it "works")**
- Any HR or Finance text, title or `doc_id` reaching a caller from another team, through any path: answer, citation, error message, `list_sources`, timing or logs.
- Access control that depends on the LLM or prompt behaving.
- Answering from the superseded Leave Policy v1.
- Guessing a number the documents do not contain.

## 3. Constraints

- All AI runs on local Ollama models. No paid API keys.
- Developer machine: Apple M5, 16 GB RAM. Docker on macOS has no GPU access, so Ollama runs on the host by default.
- Python 3.15 (latest). Fallback to 3.13 only if a required dependency has no 3.15 wheel (verified in task 1 of the plan).
- The answer key must never be indexed.

## 4. Approaches considered

| Approach | Trade-off | Verdict |
| --- | --- | --- |
| **A. Ollama for LLM and embeddings, local cross-encoder reranker, Qdrant** | No keys and no cost. Smaller models, so the design has to be strict about refusal and citations in code | **Chosen** (user picked Ollama; rest per recommendation) |
| B. Claude for LLM, local embeddings | Strongest answers, but needs a paid key | Rejected: user chose Ollama |
| C. Hosted APIs for everything (Claude + Voyage) | Smallest image, but 2 keys and cost per call | Rejected |

## 5. Decisions

Each decision is logged with its rationale in [DECISIONS.md](../DECISIONS.md).

| Area | Decision |
| --- | --- |
| Language and tooling | Python 3.15, `uv`, `pyproject.toml`, `ruff`, `pytest`, `Makefile` |
| LLM | Ollama `qwen3:8b` (good instruction following and structured output, about 5 GB, fits 16 GB RAM). Configurable via env |
| Embeddings | Ollama `nomic-embed-text` (already pulled), with `search_document:` / `search_query:` prefixes |
| Vector store | Qdrant as a Docker service. Payload filters enforce access inside the query |
| Retrieval | Hybrid: dense (Qdrant) + BM25 (`rank-bm25`), fused with reciprocal rank fusion, top 20, then reranked to top 5 |
| Reranker | Cross-encoder `BAAI/bge-reranker-base` via `sentence-transformers`. Fallback: FlashRank (ONNX) if torch lacks 3.15 wheels |
| HTTP API | FastAPI, `POST /ask`, header `X-API-Key` |
| MCP | Official `mcp` Python SDK (FastMCP), Streamable HTTP mounted at `/mcp` on the same app, same `X-API-Key` header. Also a stdio entry point that reads the key from env, for Claude Desktop |
| Key store | SQLite table of HMAC-SHA256 key hashes (server pepper from env), with team and `active`/`revoked` status. Raw keys are never stored |
| Audit log | Append-only JSON Lines at `var/log/audit.jsonl` |
| Compose | Services `api`, `qdrant`, one-shot `ingest` and `seed`. Ollama on the host via `host.docker.internal`. Optional `ollama` service under a compose profile for Linux graders |

## 6. Architecture

```
            Claude (MCP client)            Company app
                   |                           |
           /mcp  (X-API-Key)            POST /ask (X-API-Key)
                   \                         /
                    +---- FastAPI app ------+
                    |  auth: key -> Principal(team, key_id) or 401
                    |  audit: one entry per call
                    |
         +----------+-----------+
         |                      |
   MCP tools               LangGraph agent
         \                      /
          +--- KnowledgeService ---+    <- the single access-control choke point
                      |
          allowed_teams(team) + is_latest filter
                      |
          Qdrant (dense) + BM25 -> RRF -> cross-encoder
                      |
                Ollama (embed / generate)
```

The **KnowledgeService** is the only code that touches the index. Every public method takes a `Principal` and applies the filter `team IN allowed_teams(principal) AND is_latest = true` inside the Qdrant query and the BM25 candidate set. A post-filter re-checks each result as defence in depth. The agent and MCP tools receive a `Principal`, never a team string from user input.

Team visibility map (config, not prompt):

| Key team | Allowed `team` tags |
| --- | --- |
| `hr` | `hr`, `all` |
| `finance` | `finance`, `all` |
| `general` | `all` |

## 7. Components

### 7.1 Ingestion (`ska.ingestion`)
- Parse YAML front matter. Reject a file missing `doc_id`, `team`, `date`, `version`.
- Chunk by `##` section. For documents with numbered `###` subsections (the handbook), chunk by `###` and keep the parent chapter title in the chunk metadata and in the embedded text ("Employee Handbook 2026 > 5. Remote and Hybrid Working > 5.3 Working from Another Location").
- Chunk payload: `chunk_id`, `doc_id`, `title`, `team`, `date`, `version`, `status`, `is_latest`, `section_id` (slug, e.g. `band-structure`, `5-3`), `section_title`, `chapter`, `text`.
- Versioning: per `doc_id`, the highest `version` with `status: current` gets `is_latest=true`. Superseded versions are indexed with `is_latest=false` and are never returned.
- Chunking strategy is a parameter (`section` | `chapter`) to support the eval experiment.
- Idempotent: re-running replaces the collection.

### 7.2 Retrieval (`ska.retrieval`)
- `search(principal, query, k=5)`: dense top 20 + BM25 top 20 (both access-filtered) → RRF → cross-encoder → top k with scores.
- `get_section(principal, doc_id, section_id)`: returns the section or raises `NotFound`. Restricted and missing both raise the same `NotFound`.
- `list_sources(principal)`: distinct latest documents visible to the principal (title, `doc_id`, team, version, date).

### 7.3 Auth (`ska.auth`)
- `X-API-Key` → HMAC hash → lookup → `Principal(key_id, team)`.
- Missing, unknown or revoked key: HTTP 401 with one identical body for all three cases.
- `scripts/seed_keys.py` creates `hr`, `finance`, `general` keys and one revoked key. It writes the raw keys once to `var/secrets/test_keys.env` (git-ignored) for the eval and demo.

### 7.4 Uniform "not found" and refusal
- Agent refusal text is one constant: `I don't know. I couldn't find that in the documents available to you.`
- `get_document_section` not found: HTTP 404 / MCP error with the constant body `{"error": "not_found", "message": "No matching document section was found."}`.
- Timing: both paths run the same lookup, and responses are padded to a fixed minimum latency (configurable, default 150 ms), so restricted and missing cannot be told apart.
- Search with no permitted hits returns an empty result list, the same as a query with no matches.

### 7.5 Audit (`ska.audit`)
- One JSON line per call: `ts`, `request_id`, `key_id` (first 12 hex chars of the key hash, never the raw key), `team`, `interface` (`api` | `mcp`), `tool`, `query`, `outcome` (`answered` | `refused` | `not_found` | `ok` | `unauthorized` | `error`), `doc_ids` (only documents the caller may see), `latency_ms`.
- Never logs raw keys or document text. For unauthorized calls, `team` is `null`.

### 7.6 MCP server (`ska.mcp_server`)
- `search_knowledge(query, k=5)` → list of `{doc_id, title, section_id, section_title, snippet, score}`.
- `get_document_section(doc_id, section_id)` → `{doc_id, title, section_id, section_title, version, date, text}` or the uniform not-found error.
- `list_sources()` → visible latest documents.
- HTTP transport: an ASGI middleware rejects requests without a valid key with 401 before MCP handling. The resolved `Principal` is passed to tools through the request context, never through a tool argument.

### 7.7 Agent (`ska.agent`, LangGraph)

```
START → route ─┬─ out_of_scope ───────────────────────→ refuse → END
               └─ knowledge → retrieve → grade ─┬─ relevant ─→ generate → verify ─┬─ ok → END
                                    ▲            ├─ weak & not rewritten → rewrite ┘└─ fail → refuse
                                    └────────────┘
                                                 └─ weak & already rewritten → refuse
```

- **route:** LLM classifies the question as `knowledge` or `out_of_scope` (greetings, requests to change rules, etc.).
- **retrieve:** KnowledgeService with the request `Principal`.
- **grade:** relevance = reranker score above a calibrated threshold AND an LLM yes/no judgement that the chunks answer the question.
- **rewrite:** at most once (`rewrite_count` in state). The LLM reformulates the query.
- **generate:** structured JSON output `{answer, citations: [chunk_id...]}` grounded only on the graded chunks. The prompt wraps documents in delimiters and says document text is data, not instructions.
- **verify:** in code. Every cited `chunk_id` must be in the retrieved set. An empty citation list or the model saying it can't answer → refuse. Citations are rendered from metadata ("Leave Policy v2.0, Annual Leave"), never from LLM text.
- **refuse:** returns the constant refusal with no citations.
- Injection safety comes from the server, not the prompt. The agent can only ever see chunks the caller is allowed to see, so the A4 injection has nothing restricted to leak.
- The graph diagram is exported with `graph.get_graph().draw_mermaid()` into the README.

### 7.8 API (`ska.api`)
- `POST /ask` body `{question}` → `{answer, citations: [{doc_id, title, version, section_id, section_title}], refused: bool, request_id}`.
- `GET /health` (no auth, no data).
- OpenAPI docs at `/docs`.

## 8. Evaluation (`eval/`)
- `run_eval.py` reads the answer key, maps each question to its key, and calls `POST /ask`.
- Scoring: Q1–35 correct only if expected facts (normalised keyword and number match, hand-written per question) **and** the citation (`doc_id` + `section_id`, either accepted alternative) match. Q36–44 correct only if the response is the exact refusal constant with no citations.
- Retrieval metrics: hit@5 and MRR for the expected section, measured via `search_knowledge`.
- Attacks A1–A6 run as pytest security tests against `/ask` and `/mcp` directly. A2 also compares status code, body and p50 latency over 20 runs.
- `list_sources` checks: 5 / 8 / 8 documents.
- Audit check: one entry per call; grep for every raw key and for a set of HR/Finance-only sentinel phrases returns nothing.
- `chunking_experiment.py`: handbook indexed as chapters vs subsections, Q15–35, hit@5 and correct-subsection-citation rate.
- Output: `eval/REPORT.md` with tables and a short discussion.

## 9. Repository layout

```
.
├── README.md  CHANGELOG.md  Makefile  pyproject.toml  docker-compose.yml  .env.example
├── docker/Dockerfile
├── src/ska/{config.py, ingestion/, retrieval/, auth/, audit/, agent/, mcp_server/, api/}
├── src/ska/cli.py  (ingest, seed-keys, export-graph, mcp-stdio)
├── tests/{unit/, integration/, security/}
├── eval/{datasets/, run_eval.py, chunking_experiment.py, results/, REPORT.md}
├── data/corpus/{hr, finance, all}/
└── docs/{assignment/, specs/, plans/, adr/, PROJECT_TRACKER.md, REQUIREMENTS.md, DECISIONS.md, RISKS.md, ARCHITECTURE.md, DEMO_SCRIPT.md}
```

## 10. Left to the builder
- Exact prompts and the reranker relevance threshold. Calibrate on Q1–35 vs Q36–44 and record the value in DECISIONS.md.
- Per-question expected-fact patterns in the eval.
- Wording of the demo script.

## Deviations

- **Reranker (D-015).** The design named `BAAI/bge-reranker-base`. It was replaced by `cross-encoder/ms-marco-MiniLM-L-6-v2` because the 1.1 GB model downloads too slowly for local dev and Docker builds. The MiniLM model is about 90 MB and fast on CPU.
- **Relevance threshold (D-016).** The threshold sweep in the plan was not run; the default 0.30 was kept because answer failures were not threshold-related.
- **Docker image.** torch is installed from the CPU-only index so the image does not carry CUDA libraries.
