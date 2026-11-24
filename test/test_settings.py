import unittest

from utils.settings import validate_settings


class TestSettings(unittest.TestCase):
    def setUp(self):
        self.settings = {
            "nickname": "bot",
            "realname": "Test Bot",
            "username": "bot",
            "servers": {"test": {"host": "irc.example.net", "port": 6667}},
            "plugins": {"test": {}},
        }

    def test_validates_default_watchdog_configuration(self):
        self.assertTrue(validate_settings(self.settings))

    def test_accepts_server_identity_overrides(self):
        self.settings["servers"]["test"].update(
            {"nickname": "serverbot", "realname": "Server Bot", "username": "serveruser"}
        )
        self.assertTrue(validate_settings(self.settings))

    def test_accepts_server_only_identity_configuration(self):
        for identity in ("nickname", "realname", "username"):
            del self.settings[identity]
        self.settings["servers"]["test"].update(
            {"nickname": "serverbot", "realname": "Server Bot", "username": "serveruser"}
        )

        self.assertTrue(validate_settings(self.settings))

    def test_requires_missing_global_identity_per_server(self):
        del self.settings["nickname"]

        self.assertFalse(validate_settings(self.settings))

    def test_rejects_invalid_server_identity_overrides(self):
        valid_overrides = {
            "nickname": "serverbot",
            "realname": "Server Bot",
            "username": "serveruser",
        }
        for identity in ("nickname", "realname", "username"):
            for value in ("", None, 42):
                with self.subTest(identity=identity, value=value):
                    self.settings["servers"]["test"].update(valid_overrides)
                    self.settings["servers"]["test"][identity] = value
                    self.assertFalse(validate_settings(self.settings))

    def test_rejects_invalid_watchdog_timeout(self):
        self.settings["plugin_watchdog"] = {"timeout_seconds": 1}
        self.assertFalse(validate_settings(self.settings))

    def test_rejects_non_finite_watchdog_timeout(self):
        self.settings["plugin_watchdog"] = {"timeout_seconds": float("nan")}
        self.assertFalse(validate_settings(self.settings))

    def test_rejects_negative_restart_limit(self):
        self.settings["plugin_watchdog"] = {"max_restarts": -1}
        self.assertFalse(validate_settings(self.settings))

    def test_accepts_configured_watchdog(self):
        self.settings["plugin_watchdog"] = {
            "timeout_seconds": 15,
            "max_restarts": 5,
        }
        self.assertTrue(validate_settings(self.settings))

    def test_accepts_infinite_reconnect_retries(self):
        self.settings["reconnect"] = {"max_retries": None}
        self.assertTrue(validate_settings(self.settings))

    def test_rejects_negative_reconnect_retry_limit(self):
        self.settings["reconnect"] = {"max_retries": -1}
        self.assertFalse(validate_settings(self.settings))

    def test_accepts_configured_outgoing_rate_limit(self):
        self.settings["outgoing_rate_limit"] = {"messages_per_second": 2, "burst": 3}
        self.assertTrue(validate_settings(self.settings))

    def test_rejects_invalid_outgoing_rate_limit(self):
        self.settings["outgoing_rate_limit"] = {"messages_per_second": 0, "burst": 3}
        self.assertFalse(validate_settings(self.settings))

    def test_rejects_invalid_outgoing_burst(self):
        self.settings["outgoing_rate_limit"] = {"messages_per_second": 1, "burst": 0}
        self.assertFalse(validate_settings(self.settings))

    def test_rejects_invalid_outgoing_queue_size(self):
        self.settings["outgoing_rate_limit"] = {"queue_size": 0}
        self.assertFalse(validate_settings(self.settings))


if __name__ == "__main__":
    unittest.main()
