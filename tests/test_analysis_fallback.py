import unittest
from unittest.mock import patch

from analysis_window import analyze_prompt


class AnalysisFallbackTests(unittest.TestCase):
    def test_falls_back_to_local_llm_when_remote_server_fails(self):
        with patch("analysis_window.remote_client.is_remote_enabled", return_value=True), \
             patch("analysis_window.remote_client.llm_analyze",
                   side_effect=RuntimeError("server unavailable")), \
             patch("analysis_window.remote_client.local_fallback_enabled", return_value=True), \
             patch("analysis_window.ai_provider.is_ready", return_value=True), \
             patch("analysis_window.online_mode.network_enabled", return_value=True), \
             patch("analysis_window.ai_provider.ask", return_value="Buy BKB") as local:
            result = analyze_prompt("What next?", {"map": {}})

        self.assertIn("Локальный резервный анализ", result)
        self.assertIn("server unavailable", result)
        self.assertIn("Buy BKB", result)
        local.assert_called_once()

    def test_does_not_fallback_when_disabled(self):
        with patch("analysis_window.remote_client.is_remote_enabled", return_value=True), \
             patch("analysis_window.remote_client.llm_analyze",
                   side_effect=RuntimeError("server unavailable")), \
             patch("analysis_window.remote_client.local_fallback_enabled", return_value=False), \
             patch("analysis_window.ai_provider.is_ready", return_value=True), \
             patch("analysis_window.online_mode.network_enabled", return_value=True), \
             patch("analysis_window.ai_provider.ask") as local:
            with self.assertRaisesRegex(RuntimeError, "server unavailable"):
                analyze_prompt("What next?", {"map": {}})

        local.assert_not_called()


if __name__ == "__main__":
    unittest.main()
