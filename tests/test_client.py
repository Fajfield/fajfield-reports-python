"""Runs against a real report server: FAJFIELD_SERVER_DIR points at a checkout of fajfield-reports-server
(default: ../fajfield-reports-server) with `npm install` done."""
import datetime, decimal, os, socket, subprocess, sys, time, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from fajfield_reports import ReportClient, ReportError  # noqa: E402

SERVER = Path(os.environ.get("FAJFIELD_SERVER_DIR", Path(__file__).resolve().parents[2] / "fajfield-reports-server"))


def free_port():
    s = socket.socket(); s.bind(("", 0)); p = s.getsockname()[1]; s.close(); return p


class ClientTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = free_port()
        env = dict(os.environ, PORT=str(cls.port), TEMPLATES_DIR=str(SERVER / "templates"), API_KEYS="k1")
        cls.proc = subprocess.Popen(["node", "bin/fajfield-reports.js", "serve"], cwd=SERVER, env=env, stdout=subprocess.DEVNULL)
        cls.client = ReportClient(f"http://localhost:{cls.port}", api_key="k1")
        for _ in range(50):
            try: cls.client.health(); break
            except ReportError: time.sleep(0.1)

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate(); cls.proc.wait()

    def test_stored_template_with_erp_values(self):
        r = self.client.render_result("invoice", {
            "company": {"name": "Harbour Foods Co."}, "customer": {"name": "Fresh Mart", "address": "Dubai"},
            "invoice": {"no": "INV-1", "date": datetime.date(2026, 11, 30), "due": datetime.date(2026, 12, 14), "terms": "14 days"},
            "items": [{"name": "Rice", "qty": 4, "rate": decimal.Decimal("18.50"), "taxRate": decimal.Decimal("0.05")}],
        })
        self.assertTrue(r.pdf.startswith(b"%PDF-"))
        self.assertEqual(r.pages, 1)
        self.assertEqual(r.warnings, [])

    def test_template_file_and_sample(self):
        r = self.client.render_result(SERVER / "templates" / "sales.fjt", fill_missing_with_sample=True)
        self.assertEqual(r.pages, 2)

    def test_templates_and_errors(self):
        self.assertEqual(self.client.templates(), ["invoice", "sales"])
        with self.assertRaises(ReportError) as e:
            self.client.render("nope")
        self.assertEqual(e.exception.status, 404)
        with self.assertRaises(ReportError) as e:
            ReportClient(f"http://localhost:{self.port}", api_key="wrong").render("invoice")
        self.assertEqual(e.exception.status, 401)
        with self.assertRaises(ReportError) as e:
            ReportClient(f"http://localhost:{free_port()}").health()
        self.assertEqual(e.exception.status, 0)


if __name__ == "__main__":
    unittest.main()
