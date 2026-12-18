import unittest

from app.core.config import get_settings


class SettingsTests(unittest.TestCase):
    def test_defaults_keep_database_unconfigured_and_limit_cors(self) -> None:
        settings = get_settings({})

        self.assertEqual(settings.app_name, "BismarAI API")
        self.assertFalse(settings.database_configured)
        self.assertEqual(
            settings.cors_origins,
            (
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                "https://bismar-ai-forecasting-livid.vercel.app",
            ),
        )

    def test_environment_values_are_normalized(self) -> None:
        settings = get_settings(
            {
                "APP_NAME": "  BismarAI  ",
                "DATABASE_URL": " postgres://user:secret@localhost/db ",
                "CORS_ORIGINS": " https://ui.example/, ,http://localhost:5173 ",
            }
        )

        self.assertEqual(settings.app_name, "BismarAI")
        self.assertTrue(settings.database_configured)
        self.assertEqual(
            settings.cors_origins,
            (
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                "https://bismar-ai-forecasting-livid.vercel.app",
                "https://ui.example",
            ),
        )


if __name__ == "__main__":
    unittest.main()
