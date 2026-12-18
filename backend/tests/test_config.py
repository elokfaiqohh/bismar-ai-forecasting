import unittest

from app.core.config import get_settings


class SettingsTests(unittest.TestCase):
    def test_defaults_keep_database_unconfigured_and_limit_cors(self) -> None:
        settings = get_settings({})

        self.assertEqual(settings.app_name, "BismarAI API")
        self.assertFalse(settings.database_configured)
        self.assertEqual(settings.cors_origins, ("http://localhost:5173",))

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
        self.assertEqual(settings.cors_origins, ("https://ui.example", "http://localhost:5173"))


if __name__ == "__main__":
    unittest.main()
