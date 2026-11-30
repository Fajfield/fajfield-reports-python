"""Fajfield reports for Python: render Fajfield report templates (.fjt) to PDF through a Fajfield report server.

    from fajfield_reports import ReportClient

    client = ReportClient("http://localhost:8080", api_key="change-me")
    client.render_to_file("invoice", {"invoice": {"no": "INV-0452"}, "items": items}, "invoice.pdf")

Run the server with Docker or `npx @fajfield/reports-server serve`. Design templates at
https://fajfield.com/designer/report/
"""
from .client import ReportClient, RenderResult, ReportError

__all__ = ["ReportClient", "RenderResult", "ReportError"]
__version__ = "0.1.0"
