import unittest

from app.config import resolve_access_token_minutes, resolve_allowed_hosts, resolve_cors_origins


class ProductionSecurityConfigurationTests(unittest.TestCase):
    def test_development_uses_local_defaults(self):
        self.assertEqual(
            resolve_cors_origins("development", None),
            ["http://localhost:5173", "http://127.0.0.1:5173"],
        )
        self.assertEqual(resolve_allowed_hosts("development", None), ["*"])

    def test_access_token_lifetime_is_bounded(self):
        self.assertEqual(resolve_access_token_minutes(None), 30)
        self.assertEqual(resolve_access_token_minutes("5"), 5)
        self.assertEqual(resolve_access_token_minutes("120"), 120)
        for value in ("4", "121", "0", "-1", "not-a-number"):
            with self.subTest(value=value), self.assertRaises(RuntimeError):
                resolve_access_token_minutes(value)

    def test_production_requires_explicit_https_cors_origins(self):
        with self.assertRaises(RuntimeError):
            resolve_cors_origins("production", None)
        with self.assertRaises(RuntimeError):
            resolve_cors_origins("production", "http://frontend.example.com")
        with self.assertRaises(RuntimeError):
            resolve_cors_origins("production", "*")
        self.assertEqual(
            resolve_cors_origins("production", "https://citizens.example.com,https://admin.example.com"),
            ["https://citizens.example.com", "https://admin.example.com"],
        )

    def test_production_requires_explicit_hostnames(self):
        with self.assertRaises(RuntimeError):
            resolve_allowed_hosts("production", None)
        with self.assertRaises(RuntimeError):
            resolve_allowed_hosts("production", "*")
        with self.assertRaises(RuntimeError):
            resolve_allowed_hosts("production", "https://api.example.com")
        self.assertEqual(
            resolve_allowed_hosts("production", "api.example.com,api-internal.example.com"),
            ["api.example.com", "api-internal.example.com"],
        )


if __name__ == "__main__":
    unittest.main()
