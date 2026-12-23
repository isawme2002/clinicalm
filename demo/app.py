"""ClinicaLM demo: browse silver notes and try the lexicon tools on typed text.

    .venv/bin/python demo/app.py [--data data/generated/silver_v1.jsonl] [--port 8765]

Then open http://localhost:8765. Standard library only (no new packages), local only.
"""
import argparse
import json
import random
import sys
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from clinicalm.ruletag import for_checker, tag  # noqa: E402
from clinicalm.rxcheck import check, load_rules  # noqa: E402

RULES = load_rules()
PAGE = (Path(__file__).parent / "index.html").read_bytes()


def load(path):
    recs = [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]
    for r in recs:
        r["condition"] = r["source"].split(":", 1)[1] if r["source"].startswith("scenario:") else "case report"
    return recs


class Handler(BaseHTTPRequestHandler):
    def _send(self, body, ctype="application/json", code=200):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/":
            return self._send(PAGE, "text/html; charset=utf-8")
        if u.path == "/api/summary":
            conds = Counter(r["condition"] for r in RECS)
            return self._send({"n": len(RECS), "conditions": conds.most_common()})
        if u.path == "/api/notes":
            sel = [r for r in RECS if q.get("condition") in (None, "", r["condition"])]
            text = q.get("q", "").lower()
            if text:
                sel = [r for r in sel if text in r["text"].lower()]
            return self._send([r["id"] for r in sel])
        if u.path == "/api/note":
            rec = BY_ID.get(q.get("id")) or random.choice(RECS)
            errors, unchecked = check(rec, RULES)
            return self._send({**rec, "check": {"errors": errors, "unchecked": unchecked}})
        self._send({"error": "not found"}, code=404)

    def do_POST(self):
        if urlparse(self.path).path != "/api/analyze":
            return self._send({"error": "not found"}, code=404)
        n = int(self.headers.get("Content-Length", 0))
        text = json.loads(self.rfile.read(min(n, 20000)) or b"{}").get("text", "")[:5000]
        rec = tag(text)
        errors, unchecked = check(for_checker(rec), RULES)
        self._send({**rec, "check": {"errors": errors, "unchecked": unchecked}})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "data" / "generated" / "silver_v1.jsonl"))
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    RECS = load(args.data)
    BY_ID = {r["id"]: r for r in RECS}
    print(f"{len(RECS)} notes loaded. Open http://localhost:{args.port}")
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
