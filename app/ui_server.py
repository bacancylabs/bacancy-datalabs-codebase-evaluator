from __future__ import annotations
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import orchestrator
from .config import DEFAULT_TOKENS_FILE, read_tokens_file

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"


def _resolve_token(body: dict) -> str:
    token = (body.get("token") or "").strip()
    if token:
        return token
    token_name = (body.get("token_name") or "").strip()
    if not token_name:
        raise ValueError("Provide a token or a token key name")
    tokens = read_tokens_file(DEFAULT_TOKENS_FILE)
    if token_name not in tokens:
        raise ValueError(f"Missing '{token_name}' in tokens file")
    return tokens[token_name]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # keep stdout clean; nothing sensitive is ever logged anyway

    def _send_json(self, payload: dict, status: int = 200):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        if not length:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self._serve_file(TEMPLATES_DIR / "index.html", "text/html")
        elif parsed.path == "/logo.svg":
            self._serve_file(TEMPLATES_DIR / "bacancy-logo.svg", "image/svg+xml")
        elif parsed.path == "/favicon.ico" or parsed.path == "/favicon.svg":
            self._serve_file(TEMPLATES_DIR / "bacancy-emblem.svg", "image/svg+xml")
        elif parsed.path == "/api/status":
            params = parse_qs(parsed.query)
            job = orchestrator.get_job((params.get("job_id") or [""])[0])
            if not job:
                self._send_json({"error": "unknown job_id"}, 404)
            else:
                self._send_json(job.snapshot())
        elif parsed.path == "/api/download":
            params = parse_qs(parsed.query)
            job = orchestrator.get_job((params.get("job_id") or [""])[0])
            filename = (params.get("file") or [""])[0]
            if not job or not job.run_dir:
                self._send_json({"error": "unknown job_id"}, 404)
                return
            allowed = {"summary.csv", "summary.xlsx", "archive.zip"}
            if filename not in allowed:
                self._send_json({"error": "file not allowed"}, 400)
                return
            path = job.run_dir.with_suffix(".zip") if filename == "archive.zip" else job.run_dir / filename
            if not path.exists():
                self._send_json({"error": "file not found"}, 404)
                return
            self._serve_file(path, mimetypes.guess_type(str(path))[0] or "application/octet-stream", attachment=True)
        else:
            self._send_json({"error": "not found"}, 404)

    def do_POST(self):
        parsed = urlparse(self.path)
        try:
            body = self._read_json()
            if parsed.path == "/api/orgs":
                token = _resolve_token(body)
                platform = orchestrator.build_platform(
                    body["platform"], token, email=body.get("email"), host=body.get("host"),
                )
                if not hasattr(platform, "list_orgs"):
                    self._send_json({"error": "This platform has no organisation listing support"}, 400)
                else:
                    self._send_json({"orgs": platform.list_orgs()})
            elif parsed.path == "/api/discover":
                token = _resolve_token(body)
                platform = orchestrator.build_platform(
                    body["platform"], token, email=body.get("email"), host=body.get("host"),
                )
                orgs = body.get("orgs") if body.get("orgs") is not None else body.get("org")
                repos = orchestrator.discover_repos(platform, orgs)
                self._send_json({"repos": repos})
            elif parsed.path == "/api/run":
                token = _resolve_token(body)
                llm_provider = (body.get("llm_provider") or "openai").strip().lower()
                llm_api_key = ""
                if body.get("use_llm"):
                    llm_api_key = (body.get("llm_api_key") or "").strip()
                    if not llm_api_key:
                        tokens = read_tokens_file(DEFAULT_TOKENS_FILE)
                        llm_api_key = tokens.get(f"{llm_provider}_key", "")
                # start_job validates the AI key up front (before cloning anything)
                # when use_llm is set - an invalid key raises here immediately.
                job_id = orchestrator.start_job(
                    body["platform"], token, body["repos"],
                    email=body.get("email"), host=body.get("host"),
                    use_llm=bool(body.get("use_llm")), llm_provider=llm_provider,
                    llm_api_key=llm_api_key, llm_model=(body.get("llm_model") or None),
                )
                self._send_json({"job_id": job_id})
            else:
                self._send_json({"error": "not found"}, 404)
        except Exception as exc:  # noqa: BLE001 - surfaced to the UI, never crashes the server
            self._send_json({"error": str(exc)}, 400)

    def _serve_file(self, path: Path, content_type: str, attachment: bool = False):
        if not path.exists():
            self._send_json({"error": "not found"}, 404)
            return
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if attachment:
            self.send_header("Content-Disposition", f'attachment; filename="{path.name}"')
        self.end_headers()
        self.wfile.write(data)


def serve(host: str = "127.0.0.1", port: int = 8900):
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Bacancy DataLabs - Codebase Evaluator running on http://{host}:{port}")
    server.serve_forever()
