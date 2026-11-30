"""A small client for the Fajfield report server. No dependencies: only the Python standard library."""
from __future__ import annotations

import base64
import datetime as _dt
import decimal
import json
import os
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Optional, Union

Template = Union[str, Path, Mapping[str, Any]]


class ReportError(Exception):
    """The server could not render the report. `message` says what to fix; `status` is the HTTP status (0 if the server could not be reached)."""

    def __init__(self, status: int, message: str):
        super().__init__(f"{message} (HTTP {status})" if status else message)
        self.status = status
        self.message = message


@dataclass
class RenderResult:
    pdf: bytes
    pages: int
    warnings: list = field(default_factory=list)
    ms: int = 0

    def save(self, path: Union[str, Path]) -> Path:
        p = Path(path)
        p.write_bytes(self.pdf)
        return p


def _plain(o: Any) -> Any:
    """Makes typical ERP values JSON-friendly: Decimal, date and datetime, UUID, sets, dataclasses and objects."""
    if isinstance(o, decimal.Decimal):
        return float(o)
    if isinstance(o, (_dt.datetime, _dt.date, _dt.time)):
        return o.isoformat()
    if isinstance(o, uuid.UUID):
        return str(o)
    if isinstance(o, (set, frozenset, tuple)):
        return list(o)
    if hasattr(o, "__dataclass_fields__"):
        return {k: getattr(o, k) for k in o.__dataclass_fields__}
    if hasattr(o, "_asdict"):
        return o._asdict()
    if hasattr(o, "__dict__"):
        return {k: v for k, v in vars(o).items() if not k.startswith("_")}
    raise TypeError(f"{type(o).__name__} cannot be sent as report data")


class ReportClient:
    """Talks to a Fajfield report server.

    `base_url` defaults to the FAJFIELD_REPORTS_URL environment variable (or http://localhost:8080), and
    `api_key` to FAJFIELD_REPORTS_KEY.
    """

    def __init__(self, base_url: Optional[str] = None, api_key: Optional[str] = None, timeout: float = 60):
        self.base_url = (base_url or os.environ.get("FAJFIELD_REPORTS_URL") or "http://localhost:8080").rstrip("/")
        self.api_key = api_key if api_key is not None else os.environ.get("FAJFIELD_REPORTS_KEY")
        self.timeout = timeout

    # ---- reports ----
    def render(self, template: Template, data: Optional[Mapping[str, Any]] = None, *, fill_missing_with_sample: bool = False) -> bytes:
        """Renders and returns the PDF bytes. `template` is the name of a template stored on the server,
        a path to a .fjt file, or the template itself as a dict."""
        return self.render_result(template, data, fill_missing_with_sample=fill_missing_with_sample).pdf

    def render_result(self, template: Template, data: Optional[Mapping[str, Any]] = None, *, fill_missing_with_sample: bool = False) -> RenderResult:
        """Like render(), and also returns the page count and warnings (missing data, bad barcodes, …)."""
        body: dict = {"template": self._template(template)}
        if data is not None:
            body["data"] = data
        if fill_missing_with_sample:
            body["fillMissingWithSample"] = True
        res = self._call("POST", "/render?format=json", body)
        return RenderResult(base64.b64decode(res["pdf"]), int(res.get("pages", 0)), list(res.get("warnings", [])), int(res.get("ms", 0)))

    def render_to_file(self, template: Template, data: Optional[Mapping[str, Any]], path: Union[str, Path], **kw: Any) -> RenderResult:
        """Renders and saves the PDF to `path`."""
        r = self.render_result(template, data, **kw)
        r.save(path)
        return r

    # ---- server ----
    def templates(self) -> list:
        """Names of the templates stored on the server."""
        return list(self._call("GET", "/templates").get("templates", []))

    def health(self) -> dict:
        return self._call("GET", "/health")

    # ---- internals ----
    @staticmethod
    def _template(t: Template) -> Any:
        if isinstance(t, Path) or (isinstance(t, str) and t.lower().endswith(".fjt")):
            return json.loads(Path(t).read_text(encoding="utf-8"))
        return t

    def _call(self, method: str, path: str, body: Any = None) -> dict:
        headers = {"Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body, default=_plain, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(self.base_url + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read().decode("utf-8")).get("error") or e.reason
            except Exception:
                msg = str(e.reason)
            raise ReportError(e.code, msg) from None
        except urllib.error.URLError as e:
            raise ReportError(0, f"Could not reach the report server at {self.base_url}: {e.reason}. Is it running?") from None
