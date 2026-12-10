# Decision Log

Short architecture decision records. Add new entries at the bottom; never edit an accepted decision. Supersede it with a new entry instead. Longer write-ups go in `docs/adr/`.

| ID | Date | Decision | Rationale | Status |
| --- | --- | --- | --- | --- |
| D-001 | 2026-12-05 | Python 3.15 managed by `uv` | Latest Python, as requested; system Python 3.9 is too old for LangGraph and MCP. Fall back to 3.13 only if a dependency lacks 3.15 wheels | Accepted |
| D-002 | 2026-12-05 | All AI on local Ollama | Owner's choice; no paid keys, graders need no credentials | Accepted |
| D-003 | 2026-12-05 | LLM `qwen3:8b` | Strong instruction following and JSON output for its size; fits 16 GB RAM. `llama3.2` (3B) too weak for strict citation and refusal | Accepted |
| D-004 | 2026-12-05 | Embeddings `nomic-embed-text` via Ollama | Already installed, good retrieval quality, no torch dependency | Accepted |
| D-005 | 2026-12-05 | Qdrant as vector store | Payload filters apply access control inside the query; runs as a Compose service | Accepted |
| D-006 | 2026-12-05 | Hybrid dense + BM25 with RRF, then cross-encoder rerank | Numeric and named facts ("Band C", "5.3") match better lexically; reranker fixes near-miss sections (Part C traps) | Accepted |
| D-007 | 2026-12-05 | Reranker `BAAI/bge-reranker-base`, fallback FlashRank | Good accuracy on CPU; fallback avoids a torch wheel gap on 3.15 | Superseded by D-015 |
| D-008 | 2026-12-05 | Single `KnowledgeService` choke point for all index access | One place to enforce and test permissions; agent and MCP share it | Accepted |
| D-009 | 2026-12-05 | API keys stored as HMAC-SHA256 hashes in SQLite | Raw keys never at rest; revocation by status flag | Accepted |
| D-010 | 2026-12-05 | Constant refusal text and constant not-found body with latency floor | Restricted and missing must be indistinguishable in body, status and timing | Accepted |
| D-011 | 2026-12-05 | Citations rendered from chunk metadata, verified in code | A small local model can't be trusted to format citations; code guarantees every citation points at a retrieved chunk | Accepted |
| D-012 | 2026-12-05 | Ollama runs on the host by default; optional `ollama` Compose profile | Docker on macOS has no GPU access, so in-container Ollama is very slow on a Mac | Accepted |
| D-013 | 2026-12-05 | FastAPI app serves both `/ask` and MCP (`/mcp`, Streamable HTTP); stdio entry point for Claude Desktop | One auth layer and one audit layer for both interfaces | Accepted |
| D-014 | 2026-12-05 | Handbook chunked by `###` subsection with chapter context prepended | Answer key requires subsection citations; context prefix avoids losing the chapter meaning | Accepted |
| D-015 | 2026-12-05 | Supersedes D-007: reranker `cross-encoder/ms-marco-MiniLM-L-6-v2` | `bge-reranker-base` (1.1 GB) downloads too slowly for local dev and Docker builds; MiniLM (~90 MB) is fast on CPU and strong on English passage reranking | Accepted |
| D-016 | 2026-12-05 | Keep `SKA_RELEVANCE_THRESHOLD` at 0.30 (no sweep) | First full run at 0.30 gave Q36-41, Q43, Q44 correct for every key (16 of 17 refusal runs; the one miss, Q42, was an answer that was correctly free of HR content but cited an extra handbook section). The 4 answer failures were model errors with the right section retrieved (hit@5 = 1.00), not thresholds. A sweep could not fix them and each full run costs about 10 minutes of LLM calls, so none was run | Accepted |

## D-017: Next.js demo console

A small Next.js UI in `web/` for demos. Route handlers hold the seeded test keys server-side and the browser sends only a persona name. It adds no access-control logic.

## D-018: MCP DNS-rebinding protection enabled with a Host allow-list

`TransportSecuritySettings(enable_dns_rebinding_protection=True)` with `allowed_hosts` from `SKA_MCP_ALLOWED_HOSTS` (default `localhost`, `127.0.0.1`, `[::1]`, `api`, `host.docker.internal`, each with and without a `:*` port wildcard). This replaces the earlier choice to disable it. Origin is not restricted (clients send none). Auth remains the API key; the allow-list only blocks requests whose `Host` header is not one of these names. Add hosts through the env var for other deployments.

## D-019: Python 3.15 kept in the Docker image

Checked the CPU torch index (`download.pytorch.org/whl/cpu`): `torch 2.15.0+cpu` has `cp315` manylinux wheels for x86_64 and aarch64, and `python:3.15-slim` exists on Docker Hub. No fallback to 3.13 needed. The image built on 2026-12-10 with `torch 2.15.0+cpu`.
