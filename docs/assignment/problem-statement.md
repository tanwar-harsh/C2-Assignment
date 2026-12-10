# Problem Statement: Secure Knowledge Assistant

> Markdown transcription of `problem-statement.docx` (the original brief).

- **Format:** Individual project
- **Submit date:** 10 Dec 2026

## Background

A company keeps about 40 documents (policies, handbooks, runbooks, finance guidelines) in different places. Employees waste time searching, and some documents are confidential: HR files are for HR only, finance files are for finance only.

## Problem

Build an assistant that answers employee questions from these documents. It must:

- Cite the document and section behind every answer.
- Show a user only the content their team is allowed to see.
- Say "I don't know" when the documents don't contain the answer.
- Work both as a Claude tool (MCP) and as an API for company apps.

## What to Build

- **Retrieval pipeline:** split documents by section, keep team, date and version metadata, create embeddings, and rerank results.
- **MCP server** with three tools: `search_knowledge`, `get_document_section` and `list_sources`. The user's team comes from their API key, never from the question.
- **LangGraph agent** that routes the question, checks the retrieved content, rewrites the query once if needed, answers with citations, and refuses when nothing relevant is found.
- **API endpoint** `POST /ask` with API key authentication, packaged with Docker.
- **Evaluation report** with retrieval accuracy and answer accuracy.

## Rules

- **Server-side access control:** permissions are enforced by server code, never by a prompt.
- **Generic "not found":** a restricted document gets the same reply as a missing one, so its existence is never revealed.
- **Log every call:** record the time, team, tool, query and outcome, but never raw API keys or restricted content.

## Deliverables

- Code repository with README and graph diagram
- Docker setup (`docker compose up`)
- 4-5 minute screen recording
