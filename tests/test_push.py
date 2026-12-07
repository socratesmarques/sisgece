import base64
import unittest
from unittest.mock import patch
from backend.push import enabled, endpoint_allowed, valid_key


class PushValidationTests(unittest.TestCase):
    def test_endpoint_allowlist(self):
        for url in ("https://fcm.googleapis.com/fcm/send/example",
                    "https://updates.push.services.mozilla.com/wpush/v2/example",
                    "https://web.push.apple.com/example"):
            self.assertTrue(endpoint_allowed(url), url)
        for url in ("http://fcm.googleapis.com/example", "https://127.0.0.1/example",
                    "https://fcm.googleapis.com.evil.test/example",
                    "https://fcm.googleapis.com@evil.test/example",
                    "https://fcm.googleapis.com:443/example",
                    "https://evil.test/example", "https://web.push.apple.com/example#fragment"):
            self.assertFalse(endpoint_allowed(url), url)

    def test_key_validation(self):
        key = base64.urlsafe_b64encode(b"\x04" + bytes(64)).decode().rstrip("=")
        self.assertTrue(valid_key(key, 65))
        self.assertFalse(valid_key(key, 16))
        self.assertFalse(valid_key("!!!", 16))

    def test_disabled_by_default(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertFalse(enabled())
