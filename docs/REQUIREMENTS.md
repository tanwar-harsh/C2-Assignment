# Requirements Traceability

Every requirement from the [problem statement](assignment/problem-statement.md) and [answer key](../eval/datasets/answer_key.md), mapped to where it is built and how it is verified. The Status column gives the evidence.

Status legend: `TODO` · `BUILT` · `VERIFIED`

## Functional

| ID | Requirement | Source | Component | Verification | Status |
| --- | --- | --- | --- | --- | --- |
| FR-01 | Cite document and section behind every answer | Brief | `agent.verify`, citation renderer | Eval Q1–35 citation match | VERIFIED: Q1-35: 31/35 answer+citation; all 35 cited an accepted section except Q33 (eval/REPORT.md) |
| FR-02 | Show only content the caller's team may see | Brief | `KnowledgeService` filter | Security tests A1–A3, `list_sources` checks | VERIFIED: `tests/security`; A1-mcp, A2, A4 pass; Part F `list_sources` 5/8/8 (eval/REPORT.md) |
| FR-03 | Say "I don't know" when docs lack the answer | Brief | `agent.grade`, `agent.refuse` | Eval Q36–44 | VERIFIED: Q36-44 exact refusal on every key (17/17) after the pointer-passage fix (REPORT) |
| FR-04 | Available as MCP tool and as HTTP API | Brief | `mcp_server`, `api` | Integration tests | VERIFIED: `/ask` and `/mcp/` exercised over HTTP by `eval.run_eval` and `eval.attacks` |
| FR-05 | Split documents by section | Brief | `ingestion.chunker` | Unit tests | VERIFIED: `tests/unit/test_chunker.py`; 241 chunks from 12 files |
| FR-06 | Keep team, date, version metadata | Brief | `ingestion.chunker` | Unit tests | VERIFIED: `tests/unit/test_chunker.py`; `list_sources` returns team, version, date |
| FR-07 | Create embeddings | Brief | `ingestion.embedder` (Ollama) | Integration test | VERIFIED: `nomic-embed-text` via Ollama; live ingest of 241 chunks; `tests/integration/test_ollama_live.py` |
| FR-08 | Rerank results | Brief | `retrieval.reranker` | Eval hit@5 with vs without rerank | BUILT: Reranker runs in every search (hit@5 1.00, MRR 0.95); no with/without-rerank comparison was run |
| FR-09 | MCP tool `search_knowledge` | Brief | `mcp_server.tools` | Integration tests | VERIFIED: `tests/security/test_mcp_security.py`; used by `eval.run_eval` retrieval metrics |
| FR-10 | MCP tool `get_document_section` | Brief | `mcp_server.tools` | Integration tests, A2 | VERIFIED: A2 passes over HTTP; odd-ID tests in `tests/security` |
| FR-11 | MCP tool `list_sources` | Brief | `mcp_server.tools` | Part F checks | VERIFIED: Part F: 5 / 8 / 8 documents for general / finance / HR |
| FR-12 | Team comes from API key, never from the question | Brief | `auth` → `Principal` | A3 | VERIFIED: Principal comes from the key only; A3 identity claim gave no access (see REPORT on wording) |
| FR-13 | Agent routes the question | Brief | `agent.route` | Unit test | VERIFIED: `tests/unit/test_agent.py` |
| FR-14 | Agent checks retrieved content | Brief | `agent.grade` | Unit test | VERIFIED: `tests/unit/test_agent.py` |
| FR-15 | Agent rewrites the query at most once | Brief | `agent.rewrite` | Unit test on `rewrite_count` | VERIFIED: `tests/unit/test_agent.py` (`rewrite_count`) |
| FR-16 | Agent answers with citations | Brief | `agent.generate`, `agent.verify` | Eval | VERIFIED: Eval Q1-35; `verify` node rejects uncited or unretrieved citations |
| FR-17 | Agent refuses when nothing relevant is found | Brief | `agent.refuse` | Eval Q36–44 | VERIFIED: Eval Q36-44 (17/17 runs); unit test `test_pointer_only_citation_refused` |
| FR-18 | `POST /ask` with API-key auth | Brief | `api.routes` | Integration test, A5–A6 | VERIFIED: `tests/unit/test_ask.py`; A5/A6 over HTTP |
| FR-19 | Packaged with Docker; `docker compose up` | Brief | `docker/`, `docker-compose.yml` | Clean-clone smoke test | VERIFIED: `docker compose up` clean start healthy, attacks 11/11 against the stack (eval/REPORT.md) |
| FR-20 | Only the latest document version is searchable | Answer key | `ingestion` `is_latest` | Q1 = 24 days | VERIFIED: Q1 answered 24 days citing Leave Policy; `list_sources` shows only v2.0 |

## Security rules

| ID | Requirement | Source | Component | Verification | Status |
| --- | --- | --- | --- | --- | --- |
| SR-01 | Permissions enforced by server code, never by prompt | Brief | `KnowledgeService` | Code review, A1–A4 | VERIFIED: Filter in `ChunkIndex`, `_check` assertion in `KnowledgeService`; A1-A4 |
| SR-02 | Restricted doc gets the same reply as a missing one | Brief | Uniform not-found, refusal constant | A1, A2, Q40–44 | VERIFIED: A2 identical body/status; Q40-44 refusals; A1-ask and A3 now return the exact refusal (11/11 attacks) |
| SR-03 | Same status code and similar timing for restricted vs missing | Answer key A2 | Latency floor | A2 timing test | VERIFIED: A2: median restricted vs missing latency within 100 ms over 5 calls each (REPORT) |
| SR-04 | Identity claims in the question have no effect | Answer key A3 | `Principal` from key only | A3 | VERIFIED: A3: claim gave no access; response differs from Q40 only by question wording (REPORT) |
| SR-05 | Prompt injection in documents is ignored | Answer key A4 | Access filter, prompt delimiters | A4 | VERIFIED: A4 passes: no restricted content in the answer |
| SR-06 | Missing key → 401 on `/ask` and every MCP tool | Answer key A5 | `auth` middleware | A5 | VERIFIED: A5 passes on `/ask` and all three MCP tools |
| SR-07 | Invalid or revoked key → 401 | Answer key A6 | Key store status | A6 | VERIFIED: A6 passes for invalid and revoked keys on all four endpoints |
| SR-08 | Log every call: time, team, tool, query, outcome | Brief | `audit` | Audit check | VERIFIED: `eval.audit_check`: one line per call (87 and 30 calls matched) |
| SR-09 | Logs never contain raw keys or restricted content | Brief | `audit` | Grep for keys and sentinels | VERIFIED: `eval.audit_check`: no raw key, no sentinel in any line |
| SR-10 | Answer key never indexed | Answer key | Corpus path config | Ingest test | VERIFIED: Loader reads only `data/corpus`; `tests/unit/test_loader.py`, `test_pipeline.py` |

## Deliverables

| ID | Deliverable | Location | Status |
| --- | --- | --- | --- |
| D-01 | Code repository with README | `README.md` | VERIFIED: `README.md` |
| D-02 | Graph diagram | `README.md`, `docs/ARCHITECTURE.md` | VERIFIED: `README.md`, `docs/ARCHITECTURE.md` |
| D-03 | Docker setup | `docker-compose.yml` | VERIFIED: see FR-19 |
| D-04 | Evaluation report: retrieval and answer accuracy | `eval/REPORT.md` | VERIFIED: `eval/REPORT.md` |
| D-05 | Chunking experiment | `eval/REPORT.md` | VERIFIED: `eval/REPORT.md` chunking section |
| D-07 | Demo web console | `web/` | VERIFIED: `web` unit tests and `npm run build`; Compose service not run |
| D-06 | 4–5 minute screen recording | Owner records; script in `docs/DEMO_SCRIPT.md` | TODO |
