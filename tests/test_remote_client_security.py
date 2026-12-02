import unittest
from unittest.mock import Mock, patch

import remote_client


class RemoteClientSecurityTests(unittest.TestCase):
    def test_sends_bearer_token_to_protected_health_endpoint(self):
        response = Mock(status_code=200)
        response.json.return_value = {"ok": True}
        cfg = {"url": "http://pi:8765", "token": "private-token", "timeout": 1.5}
        with patch.object(remote_client, "_cfg", return_value=cfg), \
             patch.object(remote_client._session, "get", return_value=response) as get, \
             patch.object(remote_client, "_mark_ok"):
            result = remote_client.health()

        self.assertTrue(result["ok"])
        self.assertEqual(
            get.call_args.kwargs["headers"]["Authorization"],
            "Bearer private-token",
        )

    def test_never_forwards_dota_gsi_auth(self):
        state = {"map": {"clock_time": 10}, "auth": {"token": "game-secret"}}

        sanitized = remote_client._sanitize(state)

        self.assertEqual(sanitized, {"map": {"clock_time": 10}})


if __name__ == "__main__":
    unittest.main()
