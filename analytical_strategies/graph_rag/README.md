# Graph RAG (optional)

Disabled by default. This first increment provides a deterministic SQLite lexical baseline and an asynchronous adapter for an explicitly supplied SDK toolkit session. It neither generates scientific claims nor modifies the core. Run from repository root with the package installed:

    python -m analytical_strategies.graph_rag.graph_rag --enabled --project synthetic --sqlite data/synthetic_graph.sqlite --question "AI labour"

The SQLite file must already contain an authorized project snapshot written with SQLiteGraphStore. The example settings describe the intended configuration; the initial CLI uses explicit arguments instead. Output is JSON on stdout; keep real outputs under private data/. The codebook defines retrieval semantics. A graph label or SDK chunk is advisory context, not a verified evidence span.

## SDK pilot

Target [v1.7.1](https://github.com/FalkorDB/GraphRAG-SDK/releases/tag/v1.7.1), in a separate environment with FalkorDB >=4.20 according to upstream documentation. Install graphrag-sdk==1.7.1 with the appropriate explicitly approved provider extra only there. Upstream toolkit example calls GraphRAGToolkit(rag).new_session().retrieve; the inspected tagged implementation disables text-to-Cypher in this retrieval path. Pass that session to sdk_retrieve only after verifying it points at a dedicated authorized derived graph and uses approved LLM/embedding providers. The manifest maps SDK document IDs to canonical source URLs for that project. No raw ingestion, graph mutation, automatic deduplication, unrestricted Cypher, provider construction or cloud fallback is implemented here. The wrapper rejects unrecognized passage document IDs but cannot itself authenticate the caller's session or manifest. Do not expose it as a multi-tenant service before those checks are implemented.

## Storage

Reuse AnalyticalGraph and existing graph stores. SQLite is the local baseline, CSV/JSON portable backups. MongoDB and ArangoDB graph writers exist but read parity is pending. FalkorDB is preferred for the SDK; Neo4j and RDFLib/SPARQL are candidates for independent graph retrieval, not drop-in SDK backends. NetworkX is computation rather than durable storage. No silent fallback.

## Evaluation

Compare retrieved source IDs against human-adjudicated Finnish and English questions, including counterevidence and unanswerable questions. Measure precision, recall, abstention, latency, cost and leakage. Local retrieval matches graph labels, not multi-hop reasoning. SDK results are provisional. Live SDK/provider setup, graph snapshot ingestion, provenance selectors, output persistence and benchmark remain pending. No EP24 use in this pilot.

**HUMAN-IN-THE-LOOP:** collaboratively maintained by Tomi Toivio (tomi.toivio@helsinki.fi) + LaclauGPT + Language + Internet.

LaclauGPT
