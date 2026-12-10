import os
import unittest
from unittest.mock import MagicMock, Mock, patch

from app.scripts import register_version


class RegisterVersionTests(unittest.TestCase):
    def test_changed_commit_records_version_audit(self):
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.execute.side_effect = [
            Mock(fetchone=Mock(return_value=("1.0.0", "old-sha", "production", "old", "old-date"))),
            Mock(),
            Mock(),
            Mock(fetchone=Mock(return_value=("1.1.0", "new-sha", "production", "deployer", "new-date"))),
        ]

        with (
            patch.dict(
                os.environ,
                {
                    "APP_ENV": "production",
                    "REPO_DIR": "C:\\repo",
                    "DEPLOYED_BY": "deployer",
                },
            ),
            patch("app.scripts.register_version.git", return_value="new-sha"),
            patch("app.scripts.register_version.resolve_version", return_value="1.1.0"),
            patch("app.scripts.register_version.connect", return_value=connection),
        ):
            exit_code = register_version.main()

        self.assertEqual(exit_code, 0)
        audit_call = connection.execute.call_args_list[2]
        self.assertEqual(audit_call.args[0], register_version.AUDIT_SQL)
        self.assertEqual(
            audit_call.args[1],
            (
                "production",
                "1.0.0",
                "old-sha",
                "1.1.0",
                "new-sha",
                "deployer",
            ),
        )

    def test_same_commit_does_not_record_version_audit(self):
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.execute.return_value.fetchone.return_value = (
            "1.0.0",
            "same-sha",
            "production",
            "deployer",
            "date",
        )

        with (
            patch.dict(os.environ, {"APP_ENV": "production", "REPO_DIR": "C:\\repo"}),
            patch("app.scripts.register_version.git", return_value="same-sha"),
            patch("app.scripts.register_version.resolve_version", return_value="1.0.0"),
            patch("app.scripts.register_version.connect", return_value=connection),
        ):
            exit_code = register_version.main()

        self.assertEqual(exit_code, 0)
        connection.execute.assert_called_once_with(register_version.LATEST_SQL, ("production",))


if __name__ == "__main__":
    unittest.main()
