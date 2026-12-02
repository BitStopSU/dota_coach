import unittest
from unittest.mock import patch

import draft_assistant
import hero_builds


def hero(hero_id, name, roles=None):
    return {
        "id": hero_id,
        "name": f"npc_dota_hero_{name}",
        "localized_name": name.replace("_", " ").title(),
        "roles": roles or [],
        "cm_enabled": True,
    }


class DraftAssistantTests(unittest.TestCase):
    def setUp(self):
        self.catalog = {
            "1": hero(1, "ancient_apparition", ["Support", "Nuker"]),
            "2": hero(2, "huskar", ["Carry", "Durable"]),
            "3": hero(3, "juggernaut", ["Carry"]),
            "4": hero(4, "magnataur", ["Initiator", "Durable"]),
            "5": hero(5, "crystal_maiden", ["Support", "Disabler"]),
            "6": hero(6, "axe", ["Initiator", "Durable", "Disabler"]),
        }

    def test_reads_only_confirmed_picks_and_maps_team_sides(self):
        state = {
            "player": {"team": "team2"},
            "draft": {
                "activeteam": 3,
                "pick": [
                    {"team": 2, "hero_id": "3"},
                    {"team": 3, "hero_id": 2},
                    {"team": 7, "hero_id": 5},
                    {"team": 3, "hero_id": 999},
                ],
            },
        }

        parsed = draft_assistant.parse_draft_state(state, self.catalog)

        self.assertEqual([pick["hero"] for pick in parsed["allies"]],
                         ["npc_dota_hero_juggernaut"])
        self.assertEqual([pick["hero"] for pick in parsed["enemies"]],
                         ["npc_dota_hero_huskar"])
        self.assertEqual(parsed["picked_ids"], {2, 3})

    def test_does_not_infer_side_from_active_picker_or_guess_missing_picks(self):
        state = {
            "draft": {
                "activeteam": 2,
                "pick": [{"team": 3, "hero_id": 2}],
            },
        }

        result = draft_assistant.get_recommendations(state, heroes=self.catalog)

        self.assertEqual(result["recommendations"], [])
        self.assertIn("определить вашу сторону", result["message"])

    def test_waits_when_there_are_no_confirmed_picks(self):
        state = {
            "player": {"player_slot": 0},
            "draft": {"pick": [], "activeteam": 2},
        }

        result = draft_assistant.get_recommendations(state, heroes=self.catalog)

        self.assertEqual(result["recommendations"], [])
        self.assertIn("подтвержденные пики", result["message"])

    def test_counter_recommendation_explains_only_known_enemy_matchup(self):
        state = {
            "player": {"team": "radiant"},
            "draft": {
                "pick": [{"team": 3, "hero_id": 2}],
                "banned": [{"hero_id": 6}],
            },
        }

        result = draft_assistant.get_recommendations(
            state, limit=10, heroes=self.catalog
        )
        by_hero = {pick["hero"]: pick for pick in result["recommendations"]}

        self.assertIn("npc_dota_hero_ancient_apparition", by_hero)
        self.assertIn("Контрит Huskar", by_hero["npc_dota_hero_ancient_apparition"]["explanation"])
        self.assertNotIn("npc_dota_hero_huskar", by_hero)
        self.assertNotIn("npc_dota_hero_axe", by_hero)
        self.assertEqual(result["enemies"], ["Huskar"])
        self.assertEqual(result["allies"], [])

    def test_ally_synergy_and_role_fit_change_reasons(self):
        state = {
            "player": {"team": "radiant"},
            "draft": {"pick": [{"team": 2, "hero_id": 3}]},
        }
        role_map = {
            "npc_dota_hero_juggernaut": {"role": "carry"},
            "npc_dota_hero_magnataur": {"role": "offlane"},
        }
        with patch.object(hero_builds, "HERO_BUILDS", role_map):
            result = draft_assistant.get_recommendations(
                state, limit=10, heroes=self.catalog
            )

        magnus = next(
            pick for pick in result["recommendations"]
            if pick["hero"] == "npc_dota_hero_magnataur"
        )
        self.assertIn("Сочетается с Juggernaut", magnus["explanation"])
        self.assertIn("Закрывает примерную роль", magnus["explanation"])
        self.assertEqual(magnus["position_label"], "оффлейн (примерно позиция 3)")

    def test_slot_side_is_used_only_when_player_team_is_missing(self):
        state = {
            "player": {"player_slot": 128},
            "draft": {"pick": [{"team": 2, "hero_id": 3}]},
        }

        parsed = draft_assistant.parse_draft_state(state, self.catalog)

        self.assertEqual(parsed["team"], "dire")
        self.assertEqual(parsed["enemies"][0]["name"], "Juggernaut")


if __name__ == "__main__":
    unittest.main()
