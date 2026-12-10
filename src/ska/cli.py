import argparse
import sys

from ska.config import get_settings


def _ingest(args: argparse.Namespace) -> int:
    from ska.ingestion.embedder import OllamaEmbedder
    from ska.ingestion.pipeline import run_ingest
    from ska.retrieval.index import make_qdrant_client

    s = get_settings()
    n = run_ingest(
        s,
        OllamaEmbedder(s.ollama_base_url, s.embed_model),
        make_qdrant_client(s),
        strategy=args.strategy,
        collection=args.collection,
    )
    print(f"Ingested {n} chunks")
    return 0


def _seed_keys(args: argparse.Namespace) -> int:
    from ska.auth.keys import KeyStore, seed_test_keys

    s = get_settings()
    keys = seed_test_keys(KeyStore(s.key_db_path, s.key_pepper), s.test_keys_path)
    print(f"Wrote {len(keys)} test keys to {s.test_keys_path}")
    return 0


def _mcp_stdio(args: argparse.Namespace) -> int:
    from ska.mcp_server.stdio import run_stdio

    return run_stdio(get_settings())


def _export_graph(args: argparse.Namespace) -> int:
    from pathlib import Path

    from ska.agent.graph import build_agent
    from ska.config import Settings

    # Structure only: nodes are never executed, so no service, model or key is needed.
    agent = build_agent(None, None, Settings(key_pepper="export-graph"))  # type: ignore[arg-type]
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(agent.get_graph().draw_mermaid(), encoding="utf-8")
    print(f"Wrote {out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ska")
    sub = p.add_subparsers(dest="command", required=True)
    ing = sub.add_parser("ingest", help="Load corpus, embed, rebuild the index")
    ing.add_argument("--strategy", choices=["section", "chapter"])
    ing.add_argument("--collection")
    ing.set_defaults(func=_ingest)
    sk = sub.add_parser("seed-keys", help="Create (idempotently) the test API keys")
    sk.set_defaults(func=_seed_keys)
    ms = sub.add_parser("mcp-stdio", help="Serve MCP over stdio (needs SKA_API_KEY)")
    ms.set_defaults(func=_mcp_stdio)
    eg = sub.add_parser("export-graph", help="Write the agent graph as Mermaid")
    eg.add_argument("--output", default="docs/agent_graph.mmd")
    eg.set_defaults(func=_export_graph)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
