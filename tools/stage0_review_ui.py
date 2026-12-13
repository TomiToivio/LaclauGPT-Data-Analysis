"""Private Stage 0 review UI — local-only, stdlib, no new service (#273).

Held posts are raw research material. This server therefore:

* binds **127.0.0.1 only** and refuses to start otherwise;
* reads held records from a MongoDB collection and shows the text, the reason codes and the evidence;
* records a review decision (`approved` / `rejected`) with a note and a timestamp, and never deletes
  anything;
* is started by hand on the workstation — it is not part of the public demo, and nothing in the
  deployment serves it. `docs/STAGE0_REVIEW_UI.md` records that decision.

Run it on NooPunk:

    LACLAUGPT_MONGODB_URI=... python tools/stage0_review_ui.py --port 8770

The HTML is deliberately plain: an admin surface that looks like a product invites being exposed.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Iterable, Mapping
from urllib.parse import parse_qs

DEFAULT_LIMIT = 50
#: A held-record page is a convenience; it must never tie up a worker or a browser tab.
MAX_QUERY_MS = 8000


def _collection(uri: str, database: str, collection: str):
    from pymongo import MongoClient

    client = MongoClient(
        uri, serverSelectionTimeoutMS=10000, connectTimeoutMS=8000, socketTimeoutMS=40000
    )
    return client[database][collection]


def held_records(collection: Any, *, limit: int = DEFAULT_LIMIT) -> list[dict[str, Any]]:
    """Records Stage 0 held, newest first. A held record is never hidden by a silent filter."""
    query = {"stage_0.routing": "hold", "review.status": {"$ne": "REJECTED"}}
    cursor = (
        collection.find(query, {"content": 1, "source_url": 1, "stage_0": 1, "review": 1})
        .limit(limit)
        .max_time_ms(MAX_QUERY_MS)
    )
    try:
        return list(cursor)
    except Exception as exc:  # noqa: BLE001 - the page must say why, not hang
        raise RuntimeError(
            f"the held-record query hit its {MAX_QUERY_MS} ms limit ({type(exc).__name__}). "
            "A page over an unindexed stage_0.routing is a full collection scan; create the index "
            "({stage_0.routing: 1}) or point the UI at a smaller collection."
        ) from exc


def record_review(
    collection: Any,
    *,
    source_url: str,
    decision: str,
    note: str = "",
    reviewer: str = "researcher",
    now: str | None = None,
) -> dict[str, Any]:
    """Write one review decision. Append-only history, never an in-place rewrite of the past."""
    if decision not in {"approved", "rejected"}:
        raise ValueError("decision must be approved or rejected")
    stamp = now or datetime.now(timezone.utc).isoformat()
    entry = {"decision": decision, "note": note, "reviewer": reviewer, "at": stamp}
    status = "ACCEPTED" if decision == "approved" else "REJECTED"
    result = collection.update_one(
        {"source_url": source_url},
        {
            "$set": {
                "review.status": status,
                "review.reviewer": reviewer,
                "review.reviewed_at": stamp,
                "review.note": note,
            },
            "$push": {"review.history": entry},
        },
    )
    return {"matched": result.matched_count, "modified": result.modified_count, "entry": entry}


def render(records: Iterable[Mapping[str, Any]]) -> str:
    rows = []
    for record in records:
        block = record.get("stage_0") or {}
        text = (record.get("content") or {}).get("text") or ""
        reasons = ", ".join(block.get("reason_codes") or [])
        rows.append(
            "<section class=card>"
            f"<h2>{html.escape(str(record.get('source_url') or ''))}</h2>"
            f"<p class=meta>language {html.escape(str(block.get('language')))} "
            f"({html.escape(str(block.get('language_confidence')))}), "
            f"decision {html.escape(str(block.get('decision')))}, reasons {html.escape(reasons)}</p>"
            f"<pre>{html.escape(text[:4000])}</pre>"
            f"<form method=post action=/review>"
            f'<input type=hidden name=source_url value="{html.escape(str(record.get("source_url") or ""))}">'
            "<input name=note placeholder='note (optional)'>"
            "<button name=decision value=approved>Approve</button>"
            "<button name=decision value=rejected>Reject</button>"
            "</form></section>"
        )
    return (
        "<!doctype html><meta charset=utf-8><title>Stage 0 review (local)</title>"
        "<style>body{font:14px system-ui;max-width:70rem;margin:2rem auto;padding:0 1rem}"
        ".card{border:1px solid #ddd;border-radius:8px;padding:1rem;margin:1rem 0}"
        "pre{white-space:pre-wrap;background:#f7f7f7;padding:.75rem}"
        ".meta{color:#555}form{display:flex;gap:.5rem;margin-top:.5rem}</style>"
        "<h1>Stage 0 review — local only</h1>"
        f"<p>{len(rows)} held record(s). Nothing here is public and nothing is deleted.</p>"
        + "".join(rows or ["<p>No held records.</p>"])
    )


class ReviewHandler(BaseHTTPRequestHandler):
    collection: Any = None

    def _send(self, body: str, status: int = 200) -> None:
        payload = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:  # noqa: N802 - http.server API
        if self.path.split("?")[0] not in {"/", "/index.html"}:
            self._send("<p>not found</p>", 404)
            return
        try:
            self._send(render(held_records(self.collection)))
        except Exception as exc:  # noqa: BLE001 - an admin page must show the failure, not hang
            print(f"review ui: GET failed ({type(exc).__name__})", file=sys.stderr)
            self._send(
                f"<p>Could not read held records: {html.escape(type(exc).__name__)}</p>", 500
            )

    def do_POST(self) -> None:  # noqa: N802 - http.server API
        if self.path.split("?")[0] != "/review":
            self._send("<p>not found</p>", 404)
            return
        length = int(self.headers.get("Content-Length") or 0)
        form = parse_qs(self.rfile.read(length).decode("utf-8"))
        source_url = (form.get("source_url") or [""])[0]
        decision = (form.get("decision") or [""])[0]
        note = (form.get("note") or [""])[0]
        try:
            result = record_review(
                self.collection, source_url=source_url, decision=decision, note=note
            )
        except ValueError as exc:
            self._send(f"<p>{html.escape(str(exc))}</p>", 400)
            return
        print(json.dumps({"review": result}, ensure_ascii=False), file=sys.stderr)
        self._send(
            f"<p>Recorded: {html.escape(decision)} ({result['modified']} document).</p><p><a href=/>back</a></p>"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--host", default="127.0.0.1", help="loopback only; the server refuses anything else"
    )
    parser.add_argument("--port", type=int, default=8770)
    parser.add_argument(
        "--database", default=os.environ.get("LACLAUGPT_MONGODB_DATABASE", "laclaugpt")
    )
    parser.add_argument("--collection", default="ai26__records")
    args = parser.parse_args(argv)

    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        print(
            "refusing to bind off-loopback: held posts are raw research material", file=sys.stderr
        )
        return 2
    uri = os.environ.get("LACLAUGPT_MONGODB_URI") or os.environ.get("MONGODB_URI")
    if not uri:
        print("LACLAUGPT_MONGODB_URI is required", file=sys.stderr)
        return 2

    ReviewHandler.collection = _collection(uri, args.database, args.collection)
    server = HTTPServer((args.host, args.port), ReviewHandler)
    print(f"Stage 0 review UI on http://{args.host}:{args.port} (local only)", file=sys.stderr)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
