# Changelog

All notable changes to this project are documented here. Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Verified
- `docker compose up` from a clean start: all services healthy, attacks 11/11 against the stack. Qdrant image bumped to v1.20.0 to match the client.

### Fixed
- Refusal deflection: pointer / "not covered" passages (e.g. handbook 26.5) no longer count as answers. Prompt rule in grade and generate, plus a `verify` check that refuses when every cited chunk is a pointer chunk. Eval now 31/35 answerable, 17/17 refusals, 11/11 attacks.

## [0.1.0] - 2026-12-05

### Added
- Ingestion (section chunking, versions, metadata), hybrid retrieval with RRF and cross-encoder rerank, Qdrant index.
- API-key auth (HMAC hashes), uniform 401, latency floor, JSON Lines audit log.
- `KnowledgeService` access choke point; MCP tools `search_knowledge`, `get_document_section`, `list_sources` over HTTP (`/mcp/`) and stdio.
- LangGraph agent (route, retrieve, grade, rewrite, generate, verify, refuse) and `POST /ask`.
- Docker image and Compose stack (`qdrant`, `init`, `api`, optional `ollama` profile).
- Evaluation suite (`eval/`): Q1-44 scoring, attacks A1-A6 and Part F over HTTP, chunking experiment, audit check, report generator, `eval/REPORT.md`.
- `docs/ARCHITECTURE.md`, `docs/DEMO_SCRIPT.md`, README with diagrams and API reference.

### Changed
- Reranker is `cross-encoder/ms-marco-MiniLM-L-6-v2` (D-015, supersedes D-007).
- Relevance threshold kept at 0.30 after calibration run (D-016).

### Project setup
- Project structure, requirement traceability, decision log, risk register and project tracker.
- Sample corpus organized by team under `data/corpus/`.
- Problem statement transcribed to Markdown.
- Design document for the Secure Knowledge Assistant.

- Added Next.js demo console (`web/`) with compose `web` service.
