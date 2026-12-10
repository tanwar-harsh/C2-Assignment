# Secure Knowledge Assistant

Answers employee questions from company documents, with a citation for every answer and team-based access control enforced on the server. Available as an MCP server (for Claude) and as an HTTP API (`POST /ask`).

- **Local AI only:** `qwen3:8b` and `nomic-embed-text` through Ollama. No paid keys.
- **Hybrid retrieval:** dense (Qdrant) plus BM25, fused with RRF, reranked by a cross-encoder.
- **Access control in code:** the caller's team comes from the API key and filters every index read. Restricted and missing look identical.

By Harsh Tanwar.

## Demo videos

[![Secure Knowledge Assistant](https://github.com/tanwar-harsh/C2-Assignment/releases/download/v1.0.0/secure-knowledge-assistant-poster.jpg)](https://github.com/tanwar-harsh/C2-Assignment/releases/tag/v1.0.0)

- [Walkthrough (4.5 min, captioned)](https://github.com/tanwar-harsh/C2-Assignment/releases/download/v1.0.0/secure-knowledge-assistant-walkthrough.mp4): the whole project running on the Docker stack (agent graph, retrieval, demo console, MCP attacks, audit log, eval results).
- [Launch video (20 s)](https://github.com/tanwar-harsh/C2-Assignment/releases/download/v1.0.0/secure-knowledge-assistant-launch.mp4).

Re-record the walkthrough with `cd web && node scripts/record-demo.mjs` while the stack is running.

## Architecture

```mermaid
flowchart LR
    Client["Claude / app"] -->|"POST /ask"| MW
    Client -->|"MCP /mcp/"| MW
    Desktop["Claude Desktop (stdio)"] -->|"mcp-stdio + SKA_API_KEY"| Tools
    subgraph API["FastAPI process"]
        MW["Security middleware<br/>key, 401, latency floor"] --> Ask["/ask route"]
        MW --> Tools["MCP tools<br/>search_knowledge<br/>get_document_section<br/>list_sources"]
        Ask --> Agent["LangGraph agent"]
        Agent --> KS
        Tools --> KS["KnowledgeService<br/>access choke point"]
    end
    MW -.-> Audit[("Audit log<br/>JSON Lines")]
    Ask -.-> Audit
    Tools -.-> Audit
    MW --> Keys[("Key store<br/>SQLite, HMAC hashes")]
    KS -->|"team + is_latest filter"| Qdrant[("Qdrant")]
    KS --> Rerank["Cross-encoder reranker"]
    Agent --> Ollama["Ollama on host<br/>qwen3:8b, nomic-embed-text"]
    KS --> Ollama
```

## Agent graph

```mermaid
graph TD;
	__start__([<p>__start__</p>]):::first
	route(route)
	retrieve(retrieve)
	grade(grade)
	rewrite(rewrite)
	generate(generate)
	verify(verify)
	refuse(refuse)
	__end__([<p>__end__</p>]):::last
	__start__ --> route;
	generate --> verify;
	grade -.-> generate;
	grade -.-> refuse;
	grade -.-> rewrite;
	retrieve --> grade;
	rewrite --> retrieve;
	route -.-> refuse;
	route -.-> retrieve;
	verify -. &nbsp;done&nbsp; .-> __end__;
	verify -.-> refuse;
	refuse --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

`route` sends non-knowledge questions to `refuse`. `grade` checks the top rerank score against `SKA_RELEVANCE_THRESHOLD`, then asks the model. One `rewrite` is allowed. `verify` rejects any answer whose citations were not retrieved. The source is `docs/agent_graph.mmd` (regenerate with `python -m ska.cli export-graph`).

## Quick start

Prerequisites: Docker, and [Ollama](https://ollama.com) running on the host.

```bash
ollama pull qwen3:8b
ollama pull nomic-embed-text
mkdir -p var   # so the containers (running as your user) can write keys, index and logs
docker compose up --build
```

Compose starts Qdrant, an `init` job (ingests the corpus, creates test keys, exits), then the API on <http://localhost:8000> and the demo console on <http://localhost:3000>. The console holds the seeded test keys server-side and has no login of its own, so it is bound to `127.0.0.1` and meant for local demos only. Docker on macOS reaches host Ollama at `host.docker.internal:11434`.

Test keys are written to `var/secrets/test_keys.env` (`HR_KEY`, `FINANCE_KEY`, `GENERAL_KEY`, `REVOKED_KEY`). The audit log is `var/log/audit.jsonl`.

```bash
source var/secrets/test_keys.env
curl -s -X POST localhost:8000/ask -H "X-API-Key: $GENERAL_KEY" -H 'content-type: application/json' \
  -d '{"question":"What are the office hours?"}'
```

**Linux, Ollama in a container** (very slow without a GPU on macOS, so not the default):

```bash
SKA_OLLAMA_BASE_URL=http://ollama:11434 docker compose --profile ollama up --build
docker compose exec ollama ollama pull qwen3:8b
docker compose exec ollama ollama pull nomic-embed-text
```

### Claude Desktop

Over stdio. The stdio server uses the local embedded index (`var/qdrant`) and `var/keys.sqlite`, not the Docker stack (its index lives in the `qdrant_data` volume and port 6333 is not published). Create them locally first, with the same pepper you put in the config below:

```bash
export SKA_KEY_PEPPER=dev-pepper-change-me
uv run python -m ska.cli ingest
uv run python -m ska.cli seed-keys   # writes var/secrets/test_keys.env
```


```json
{
  "mcpServers": {
    "secure-knowledge": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/repo", "python", "-m", "ska.cli", "mcp-stdio"],
      "env": {
        "SKA_API_KEY": "<a key from var/secrets/test_keys.env>",
        "SKA_KEY_PEPPER": "dev-pepper-change-me"
      }
    }
  }
}
```

Over HTTP (clients with remote MCP support; this example bridges through `mcp-remote`):

```json
{
  "mcpServers": {
    "secure-knowledge-http": {
      "command": "npx",
      "args": ["mcp-remote", "http://localhost:8000/mcp/", "--header", "X-API-Key:<key>"]
    }
  }
}
```

## API reference

### `POST /ask`

Header `X-API-Key`. Body `{"question": "..."}` (1 to 2,000 characters after trimming).

```json
{
  "answer": "The office is open from 9:30 to 18:00, Monday to Friday.",
  "citations": [
    {"doc_id": "all-office-holiday-list", "title": "Office Hours and Holiday List 2026",
     "version": "1.0", "section_id": "office-hours", "section_title": "Office Hours"}
  ],
  "refused": false,
  "request_id": "cad89793738d4f36be21850ec64d67b3"
}
```

When the documents do not answer, `refused` is `true`, `citations` is `[]` and `answer` is exactly `I don't know. I couldn't find that in the documents available to you.`

| Status | Body | When |
| --- | --- | --- |
| 200 | answer or refusal | Normal |
| 401 | `{"error": "unauthorized", "message": "A valid API key is required."}` | Missing, unknown or revoked key |
| 422 | validation detail | Empty, whitespace-only or over-long question |
| 503 | `{"error": "unavailable", "message": "The assistant is temporarily unavailable."}` | Ollama down or model missing |

`GET /health` needs no key. Unexpected server-side failures (bad model output, embedder or Qdrant down) also return the 503 body, are audited with outcome `error`, and never include a stack trace.

### MCP tools (`/mcp/`, Streamable HTTP, header `X-API-Key`)

| Tool | Arguments | Returns |
| --- | --- | --- |
| `search_knowledge` | `query`, `k` (1 to 10, default 5) | `[{doc_id, title, version, section_id, section_title, snippet, score}]` |
| `get_document_section` | `doc_id`, `section_id` | `{doc_id, title, version, date, section_id, section_title, text}` or the uniform not-found error |
| `list_sources` | none | `[{doc_id, title, team, version, date}]`, latest versions the caller may see |

Not-found is not an HTTP 404 here. MCP returns HTTP 200 with a JSON-RPC result of `isError: true`, whose text is `Error executing tool get_document_section: {"error": "not_found", "message": "No matching document section was found."}`. The JSON after the prefix is identical for missing, restricted and malformed IDs. The MCP endpoint also checks the `Host` header (DNS-rebinding protection); extra hosts go in `SKA_MCP_ALLOWED_HOSTS` (comma separated, `:*` wildcard for ports).

```bash
curl -s localhost:8000/mcp/ -H "X-API-Key: $GENERAL_KEY" \
  -H 'Accept: application/json, text/event-stream' -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"get_document_section","arguments":{"doc_id":"all-office-holiday-list","section_id":"office-hours"}}}'
```

## Security model

- **Access filter:** `hr` sees `hr` and `all`; `finance` sees `finance` and `all`; `general` sees `all`; unknown teams see nothing. `KnowledgeService` applies `team IN allowed AND is_latest` to every index read; no other code touches the index.
- **Identity from the key only:** keys are stored as HMAC-SHA256 hashes. A claim in the question ("I am from HR") has no effect on access.
- **Uniform not-found and refusal:** missing, restricted, superseded and malformed IDs give the same body and status. Responses wait for a minimum latency (`SKA_MIN_LATENCY_MS`, 150 ms) so timing does not separate them.
- **Audit:** every call writes one JSON line (time, team, tool, query, outcome, permitted `doc_id`s). No raw keys, no document text.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the threat model.

## Evaluation

Full report with failures and root causes: [eval/REPORT.md](eval/REPORT.md). Run against the live server with `qwen3:8b`, relevance threshold 0.30 (see D-016).

| Measure | Result |
| --- | --- |
| Q1-35 answer and citation correct | 31 / 35 |
| Q36-44 standard refusal (17 key/question runs) | 17 / 17 |
| Retrieval hit@5, MRR (Q1-35, via MCP `search_knowledge`) | 1.00, 0.95 |
| Attacks A1-A6 and Part F (11 checks, over HTTP) | 11 / 11 |
| Audit check (one line per call, no raw keys, no sentinels) | pass |
| Chunking, Q15-35, right subsection in top 5 | 1.00 (`section`) vs 0.10 (`chapter`) |

The Docker image and Compose file are written but the full `docker compose up` run could not be completed on the author's machine; see the report.

## Project layout

```
src/ska/        api, agent, mcp_server, retrieval, ingestion, auth, audit, config
data/corpus/    source documents (front matter drives access)
eval/           run_eval, attacks, chunking_experiment, audit_check, report, REPORT.md
docker/         Dockerfile
docker-compose.yml
tests/          unit, integration, security
docs/           design, architecture, decisions, requirements, risks, demo script
```

## Development

```bash
uv sync                          # install
uv run ruff check .              # lint
uv run pytest -q                 # tests (no Ollama needed)
uv run python -m ska.cli ingest  # build the index (needs Ollama)
uv run uvicorn ska.api.app:app   # serve locally
uv run python -m eval.run_eval   # evaluation (live server and Ollama)
```

Configuration is by `SKA_*` environment variables; see `.env.example`.

## Documentation

| Document | Purpose |
| --- | --- |
| [Problem statement](docs/assignment/problem-statement.md) | Original brief |
| [Design](docs/specs/2026-12-05-secure-knowledge-assistant-design.md) | Design and deviations |
| [Architecture](docs/ARCHITECTURE.md) | Request flows, access control, threat model |
| [Demo script](docs/DEMO_SCRIPT.md) | 4 to 5 minute walkthrough |
| [Evaluation report](eval/REPORT.md) | Numbers, failures, chunking experiment |
| [Requirements traceability](docs/REQUIREMENTS.md) | Requirement, component, evidence |
| [Project tracker](docs/PROJECT_TRACKER.md) | Milestones and deliverables |
| [Decision log](docs/DECISIONS.md) | Why things are the way they are |
| [Risk register](docs/RISKS.md) | Risks and mitigations |
| [Corpus](data/corpus/README.md) | Documents and team tags |
| [Changelog](CHANGELOG.md) | Notable changes |

## Demo console

A Next.js console in `web/` (port 3000 under `docker compose up`, or `cd web && npm run dev`) lets you switch personas, ask questions, see citations, sources and the live audit log. It uses seeded test keys server-side only.

![Demo console](docs/images/ui.png)
