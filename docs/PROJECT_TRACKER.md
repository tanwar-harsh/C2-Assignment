# Project Tracker

- **Project:** Secure Knowledge Assistant
- **Owner:** Harsh Tanwar
- **Due:** 2026-12-10
- **Last updated:** 2026-12-05

Status legend: `TODO` · `IN PROGRESS` · `BLOCKED` · `DONE`

## Milestones

| ID | Milestone | Target | Status |
| --- | --- | --- | --- |
| M0 | Setup, requirements, design approved | 2026-12-05 | DONE |
| M1 | Ingestion and retrieval (chunking, metadata, embeddings, hybrid, rerank) | 2026-12-06 | DONE |
| M2 | Auth, audit log, KnowledgeService access control | 2026-12-07 | DONE |
| M3 | MCP server (3 tools) | 2026-12-07 | DONE |
| M4 | LangGraph agent and `POST /ask` | 2026-12-08 | DONE |
| M5 | Docker Compose (`docker compose up`) | 2026-12-10 | DONE |
| M6 | Evaluation, security tests, chunking experiment, report | 2026-12-09 | DONE |
| M7 | README, graph diagram, demo script, recording | 2026-12-10 | DONE (recording by owner) |
| M8 | Next.js demo console (`web/`) | 2026-12-09 | DONE |

## Task board

| Task | Milestone | Status | Notes |
| --- | --- | --- | --- |
| Organize sample corpus by team | M0 | DONE | `data/corpus/{hr,finance,all}` |
| Install uv + Python 3.15.2 | M0 | DONE | |
| Write design doc | M0 | DONE | [design](specs/2026-12-05-secure-knowledge-assistant-design.md) |
| Design approved by owner | M0 | DONE | 2026-12-05 |
| Implementation plan | M0 | DONE | [plan](plans/2026-12-05-secure-knowledge-assistant.md) |
| Pull Ollama `qwen3:8b` | M1 | DONE | about 5 GB |

| Ingestion, retrieval, auth, audit, MCP, agent, `/ask` (plan tasks 1-9) | M1-M4 | DONE | see final report |
| Docker image and Compose file | M5 | DONE | Clean start healthy in 16 s; attacks 11/11 against the stack (2026-12-10) |
| Evaluation suite, attacks, chunking experiment, report | M6 | DONE | [report](../eval/REPORT.md): 31/35, 17/17, 11/11 (after refusal-deflection fix) |
| README, architecture, demo script | M7 | DONE | Recording not made |
| Next.js demo console in `web/` (personas, ask, citations, sources, audit panel); Compose `web` service | M8 | DONE | Server-side keys, loopback-bound port 3000; `npm test` and `npm run build` pass. Compose service verified 2026-12-10 |
| Final-review fix wave (audit gaps, pointer regex, reseed, stdio, DNS-rebinding, Docker user) | M5-M8 | DONE | See `.superpowers/.../fix-final-report.md` |

## Deliverables checklist

- [x] Code repository with README
- [x] Graph diagram in README
- [x] `docker compose up` works from a clean clone
- [x] Evaluation report (`eval/REPORT.md`)
- [x] 4–5 minute screen recording ([release v1.0.0](https://github.com/tanwar-harsh/C2-Assignment/releases/tag/v1.0.0))

## Log

| Date | Update |
| --- | --- |
| 2026-12-10 | Docker verified: images built, `docker compose up` clean start healthy, attacks 11/11 and audit check pass on the stack; Qdrant v1.20.0 |
| 2026-12-05 | Final review fixes applied (D-018, D-019); Docker still not run on this machine |
| 2026-12-05 | Build complete, eval run (31/35, 16/17, 9/11 attacks), docs written; Compose stack not verified |
| 2026-12-05 | Requirements reviewed, corpus organized, tooling installed, design drafted |
