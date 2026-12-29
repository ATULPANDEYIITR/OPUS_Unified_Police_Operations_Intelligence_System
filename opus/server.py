"""Local-only HTTP API and static dashboard for OPUS."""

from __future__ import annotations

import argparse
import ipaddress
import json
import logging
import mimetypes
import os
import socket
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .errors import ConflictError, NotFoundError, OPUSException, PayloadTooLargeError, ValidationError
from .store import OPUSStore
from .json_input import decode_json_object

LOGGER = logging.getLogger("opus")
MAX_BODY_BYTES = 64 * 1024
STATIC_FILES = {"/": "index.html", "/index.html": "index.html", "/app.js": "app.js", "/styles.css": "styles.css"}


class OPUSHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], store: OPUSStore):
        self.store = store
        self.address_family = socket.AF_INET6 if ":" in address[0] else socket.AF_INET
        super().__init__(address, OPUSRequestHandler)


class OPUSRequestHandler(BaseHTTPRequestHandler):
    server: OPUSHTTPServer
    protocol_version = "HTTP/1.1"

    def parse_request(self) -> bool:
        """Create a fresh correlation context for each HTTP request."""
        self.request_id = secrets.token_hex(16)
        self.request_started_at = time.perf_counter()
        self.response_status: int | None = None
        return super().parse_request()

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        """Return safe JSON for parser errors and unsupported HTTP methods."""
        safe_messages = {
            400: "Bad request.",
            404: "Resource was not found.",
            405: "Method is not allowed.",
            413: "Request body is too large.",
            414: "Request target is too long.",
            501: "HTTP method is not supported.",
        }
        self._json(code, {"error": safe_messages.get(code, "Request could not be processed.")})

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.response_status = status
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Request-ID", self.request_id)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; form-action 'self'")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)
        self.close_connection = True

    def _json(self, status: int, payload: object) -> None:
        self._send(status, json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _read_json(self) -> dict[str, object]:
        if self.headers.get("Transfer-Encoding"):
            raise ValidationError("Transfer-Encoding is not supported.")
        if self.headers.get_content_type() != "application/json":
            raise ValidationError("Content-Type must be application/json.")
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            raise ValidationError("Content-Length is required.")
        try:
            length = int(raw_length)
        except ValueError as exc:
            raise ValidationError("Content-Length is invalid.") from exc
        if length < 0:
            raise ValidationError("Content-Length must not be negative.")
        if length > MAX_BODY_BYTES:
            raise PayloadTooLargeError(f"Request body must not exceed {MAX_BODY_BYTES} bytes.")
        try:
            payload = decode_json_object(self.rfile.read(length))
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        return payload

    def _handle_error(self, error: Exception) -> None:
        if isinstance(error, NotFoundError):
            status = 404
        elif isinstance(error, ConflictError):
            status = 409
        elif isinstance(error, PayloadTooLargeError):
            status = 413
        elif isinstance(error, OPUSException):
            status = 400
        else:
            LOGGER.exception("Unexpected request failure request_id=%s", self.request_id)
            status, error = 500, RuntimeError("The request could not be completed.")
        self._json(status, {"error": str(error)})

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler interface
        try:
            parsed = urlsplit(self.path)
            if parsed.path in STATIC_FILES:
                self._serve_static(STATIC_FILES[parsed.path])
                return
            query, store = parse_qs(parsed.query, keep_blank_values=False), self.server.store
            if parsed.path == "/api/health":
                self._json(200, {"status": "ok", "service": "OPUS"})
            elif parsed.path == "/api/summary":
                self._json(200, store.summary())
            elif parsed.path == "/api/incidents/page":
                raw_limit = self._one(query, "limit") or "25"
                if not raw_limit.isdecimal():
                    raise ValidationError("limit must be an integer between 1 and 100.")
                page = store.list_incidents_page(
                    status=self._one(query, "status"),
                    severity=self._one(query, "severity"),
                    limit=int(raw_limit),
                    cursor=self._one(query, "cursor"),
                )
                self._json(200, page)
            elif parsed.path == "/api/incidents":
                self._json(200, {"items": store.list_incidents(self._one(query, "status"))})
            elif parsed.path == "/api/units":
                self._json(200, {"items": store.list_units(self._one(query, "status"))})
            elif parsed.path == "/api/dispatches/page":
                raw_limit = self._one(query, "limit") or "25"
                if not raw_limit.isdecimal():
                    raise ValidationError("limit must be an integer between 1 and 100.")
                self._json(200, store.list_dispatches_page(
                    status=self._one(query, "status"),
                    limit=int(raw_limit),
                    cursor=self._one(query, "cursor"),
                ))
            elif parsed.path == "/api/dispatches":
                self._json(200, {"items": store.list_dispatches()})
            elif parsed.path == "/api/audit/page":
                raw_limit = self._one(query, "limit") or "25"
                if not raw_limit.isdecimal():
                    raise ValidationError("limit must be an integer between 1 and 100.")
                self._json(200, store.list_audit_events_page(
                    limit=int(raw_limit),
                    cursor=self._one(query, "cursor"),
                    entity_type=self._one(query, "entity_type"),
                    entity_id=self._one(query, "entity_id"),
                ))
            elif parsed.path == "/api/audit":
                raw_limit = self._one(query, "limit") or "100"
                if not raw_limit.isdecimal():
                    raise ValidationError("limit must be an integer between 1 and 500.")
                self._json(200, {"items": store.list_audit_events(int(raw_limit))})
            elif parsed.path.startswith("/api/incidents/") and parsed.path.endswith("/audit"):
                parts = parsed.path.strip("/").split("/")
                if len(parts) != 4:
                    raise NotFoundError("Resource was not found.")
                raw_limit = self._one(query, "limit") or "25"
                if not raw_limit.isdecimal():
                    raise ValidationError("limit must be an integer between 1 and 100.")
                self._json(200, store.list_incident_audit_events(
                    parts[2], limit=int(raw_limit), cursor=self._one(query, "cursor")
                ))
            elif parsed.path.startswith("/api/incidents/"):
                parts = parsed.path.strip("/").split("/")
                if len(parts) != 3 or parts[0] != "api" or parts[1] != "incidents":
                    self._json(404, {"error": "Resource was not found."})
                else:
                    self._json(200, store.get_incident(parts[2]))
            else:
                self._json(404, {"error": "Resource was not found."})
        except Exception as error:
            self._handle_error(error)

    def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler interface
        try:
            parsed, payload = urlsplit(self.path), self._read_json()
            store = self.server.store
            if parsed.path == "/api/incidents":
                result = store.create_incident(kind=payload.get("kind"), severity=payload.get("severity"),
                                               description=payload.get("description"), location=payload.get("location"))
                self._json(201, result)
            elif parsed.path == "/api/units":
                self._json(201, store.create_unit(name=payload.get("name"), unit_type=payload.get("unit_type")))
            elif parsed.path.startswith("/api/incidents/") and parsed.path.endswith("/dispatch"):
                parts = parsed.path.strip("/").split("/")
                if len(parts) != 4:
                    raise NotFoundError("Resource was not found.")
                result = store.create_dispatch(incident_id=parts[2], unit_id=payload.get("unit_id"),
                                               notes=payload.get("notes", ""))
                self._json(201, result)
            else:
                self._json(404, {"error": "Resource was not found."})
        except Exception as error:
            self._handle_error(error)

    def do_PATCH(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler interface
        try:
            parsed, payload = urlsplit(self.path), self._read_json()
            parts = parsed.path.strip("/").split("/")
            if len(parts) != 4 or parts[0] != "api" or parts[3] != "status":
                self._json(404, {"error": "Resource was not found."})
                return
            identifier, status = parts[2], payload.get("status")
            if parts[1] == "incidents":
                result = self.server.store.update_incident_status(identifier, status)
            elif parts[1] == "units":
                result = self.server.store.set_unit_status(identifier, status)
            elif parts[1] == "dispatches":
                result = self.server.store.update_dispatch_status(identifier, status)
            else:
                self._json(404, {"error": "Resource was not found."})
                return
            self._json(200, result)
        except Exception as error:
            self._handle_error(error)

    def _serve_static(self, filename: str) -> None:
        asset_path = Path(__file__).resolve().parent / "static" / filename
        try:
            body = asset_path.read_bytes()
        except OSError:
            self._json(500, {"error": "Dashboard asset is unavailable."})
            return
        content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type == "application/javascript":
            content_type += "; charset=utf-8"
        self._send(200, body, content_type)

    @staticmethod
    def _one(query: dict[str, list[str]], key: str) -> str | None:
        values = query.get(key)
        if not values:
            return None
        if len(values) != 1:
            raise ValidationError(f"Only one {key} value is allowed.")
        return values[0]

    def do_PUT(self) -> None:  # noqa: N802
        self._json(405, {"error": "Method not allowed."})

    def do_DELETE(self) -> None:  # noqa: N802
        self._json(405, {"error": "Deletion is disabled for this demonstrator."})

    def log_message(self, format_string: str, *args: object) -> None:
        """Emit structured request metadata without query strings or payloads."""
        try:
            path = urlsplit(self.path).path
        except ValueError:
            path = "/<invalid>"
        started = getattr(self, "request_started_at", time.perf_counter())
        record = {
            "event": "http_request",
            "request_id": getattr(self, "request_id", None),
            "method": getattr(self, "command", None),
            "path": path,
            "status": getattr(self, "response_status", None),
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        }
        LOGGER.info("%s", json.dumps(record, sort_keys=True, separators=(",", ":")))


def _assert_loopback(host: str) -> None:
    """Prevent accidental exposure of this unauthenticated local demonstrator."""
    try:
        addresses = {ipaddress.ip_address(host)}
    except ValueError:
        if host != "localhost":
            raise ValueError("OPUS only supports loopback hosts (127.0.0.1, ::1, or localhost).")
        try:
            addresses = {ipaddress.ip_address(item[4][0]) for item in socket.getaddrinfo(host, None)}
        except OSError as exc:
            raise ValueError("localhost could not be resolved to a loopback address.") from exc
    if not addresses or not all(address.is_loopback for address in addresses):
        raise ValueError("OPUS only supports loopback hosts (127.0.0.1, ::1, or localhost).")


def create_server(store: OPUSStore, host: str = "127.0.0.1", port: int = 8080) -> OPUSHTTPServer:
    _assert_loopback(host)
    if isinstance(port, bool) or not isinstance(port, int) or not (port == 0 or 1 <= port <= 65535):
        raise ValueError("Port must be between 1 and 65535.")
    store.initialize()
    address = (host, port, 0, 0) if ":" in host else (host, port)
    return OPUSHTTPServer(address, store)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the local OPUS operations coordination demonstrator.")
    parser.add_argument("--host", default="127.0.0.1", help="Loopback address only (default: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=8080, help="HTTP port (default: 8080).")
    parser.add_argument("--db", default=os.environ.get("OPUS_DB_PATH", "data/opus.sqlite3"),
                        help="SQLite database path (default: OPUS_DB_PATH or data/opus.sqlite3).")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        server = create_server(OPUSStore(args.db), args.host, args.port)
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))
    LOGGER.info("OPUS listening on http://%s:%s", *server.server_address)
    LOGGER.info("Database: %s", Path(args.db).expanduser().resolve())
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        LOGGER.info("Shutting down OPUS")
    finally:
        server.server_close()
    return 0
