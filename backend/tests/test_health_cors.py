import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app


class HealthCorsTests(unittest.TestCase):
    def test_health_preflight_allows_vercel_origin(self) -> None:
        client = TestClient(app)
        response = client.options(
            "/api/health",
            headers={
                "Origin": "https://bismar-ai-forecasting-livid.vercel.app",
                "Access-Control-Request-Method": "GET",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers.get("access-control-allow-origin"),
            "https://bismar-ai-forecasting-livid.vercel.app",
        )

    def test_health_get_returns_ok_payload_shape(self) -> None:
        client = TestClient(app)
        with patch("app.main.check_database_connection", return_value="not_configured"):
            response = client.get("/api/health")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["service"], "bismarai-api")
        self.assertIn("dependencies", body)
