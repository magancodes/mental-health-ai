"""Named demo accounts sign in without a password shipped in the app."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from karma.auth import authenticate
from karma.config import Settings


class DemoAccountTests(unittest.TestCase):
    def test_picker_signs_in_a_known_account_when_enabled(self):
        settings = Settings(karma_demo_login=True, karma_demo_passwords="")
        with patch("karma.auth.get_settings", return_value=settings):
            user = authenticate("meera", "")
        self.assertIsNotNone(user)
        self.assertEqual(user.id, "meera")
        self.assertEqual(user.name, "Meera Sen")

    def test_picker_is_off_unless_demo_login_is_enabled(self):
        settings = Settings(karma_demo_login=False, karma_demo_passwords="")
        with patch("karma.auth.get_settings", return_value=settings):
            self.assertIsNone(authenticate("meera", ""))

    def test_unknown_name_is_rejected(self):
        settings = Settings(karma_demo_login=True, karma_demo_passwords="")
        with patch("karma.auth.get_settings", return_value=settings):
            self.assertIsNone(authenticate("nobody", ""))

    def test_supplied_password_must_match_env_when_one_is_set(self):
        settings = Settings(
            karma_demo_login=True,
            karma_demo_passwords='{"meera":"secret-value"}',
        )
        with patch("karma.auth.get_settings", return_value=settings):
            self.assertIsNone(authenticate("meera", "nope"))
            matched = authenticate("meera", "secret-value")
            self.assertEqual(matched.id, "meera")
            self.assertEqual(authenticate("arjun", "").id, "arjun")


if __name__ == "__main__":
    unittest.main()
