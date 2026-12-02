import unittest
from unittest.mock import patch

import rules


class RulesDraftIntegrationTests(unittest.TestCase):
    def test_pregame_analysis_keeps_draft_recommendations(self):
        advice = {
            "available": True,
            "message": "draft advice",
            "allies": [],
            "enemies": [],
            "recommendations": [],
        }
        state = {"map": {"clock_time": -30}, "hero": {"name": ""}}

        with patch(
            "rules.draft_assistant.get_recommendations", return_value=advice
        ):
            result = rules.analyze_grouped(state, side_effects=False)

        self.assertEqual(result["draft"], advice)


if __name__ == "__main__":
    unittest.main()
