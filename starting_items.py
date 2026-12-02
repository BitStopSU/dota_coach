STARTING_ITEMS = {
    "carry_melee": [
        "Quelling Blade", "Tango", "Slippers of Agility",
        "Circlet", "Iron Branch"
    ],
    "carry_ranged": [
        "Tango", "Slippers of Agility", "Circlet",
        "Iron Branch", "Iron Branch"
    ],
    "mid": [
        "Tango", "Circlet", "Iron Branch", "Iron Branch",
        "Faerie Fire"
    ],
    "offlane": [
        "Tango", "Stout Shield", "Quelling Blade",
        "Iron Branch", "Iron Branch"
    ],
    "support": [
        "Tango", "Blood Grenade", "Observer Ward",
        "Sentry Ward", "Smoke of Deceit"
    ],
    "hard_support": [
        "Tango", "Blood Grenade", "Observer Ward",
        "Sentry Ward", "Smoke of Deceit"
    ],
}

HERO_ROLES = {
    # Carry melee
    "Anti-Mage": "carry_melee",
    "Juggernaut": "carry_melee",
    "Phantom Assassin": "carry_melee",
    "Faceless Void": "carry_melee",
    "Slark": "carry_melee",
    "Monkey King": "carry_melee",
    "Ursa": "carry_melee",
    "Wraith King": "carry_melee",
    "Lifestealer": "carry_melee",
    "Chaos Knight": "carry_melee",
    "Sven": "carry_melee",
    "Troll Warlord": "carry_melee",
    "Bloodseeker": "carry_melee",
    "Lycan": "carry_melee",

    # Carry ranged
    "Terrorblade": "carry_ranged",
    "Drow Ranger": "carry_ranged",
    "Medusa": "carry_ranged",
    "Sniper": "carry_ranged",
    "Luna": "carry_ranged",
    "Clinkz": "carry_ranged",
    "Morphling": "carry_ranged",
    "Gyrocopter": "carry_ranged",

    # Mid
    "Invoker": "mid",
    "Storm Spirit": "mid",
    "Queen of Pain": "mid",
    "Shadow Fiend": "mid",
    "Puck": "mid",
    "Ember Spirit": "mid",
    "Zeus": "mid",
    "Lina": "mid",
    "Tinker": "mid",
    "Void Spirit": "mid",
    "Outworld Devourer": "mid",
    "Templar Assassin": "mid",
    "Death Prophet": "mid",
    "Leshrac": "mid",
    "Meepo": "mid",
    "Pugna": "mid",
    "Tiny": "mid",
    "Windranger": "mid",

    # Offlane
    "Axe": "offlane",
    "Bristleback": "offlane",
    "Tidehunter": "offlane",
    "Mars": "offlane",
    "Underlord": "offlane",
    "Beastmaster": "offlane",
    "Centaur Warrunner": "offlane",
    "Timbersaw": "offlane",
    "Sand King": "offlane",
    "Dark Seer": "offlane",
    "Legion Commander": "offlane",
    "Doom": "offlane",
    "Night Stalker": "offlane",

    # Support
    "Crystal Maiden": "support",
    "Lion": "support",
    "Witch Doctor": "support",
    "Shadow Shaman": "support",
    "Warlock": "support",
    "Dazzle": "support",
    "Jakiro": "support",
    "Ogre Magi": "support",
    "Silencer": "support",
    "Skywrath Mage": "support",

    # Hard support
    "Oracle": "hard_support",
    "Io": "hard_support",
    "Chen": "hard_support",
    "Bane": "hard_support",
    "Shadow Demon": "hard_support",
    "Visage": "hard_support",
    "Winter Wyvern": "hard_support",
    "Snapfire": "hard_support",
    "Marci": "hard_support",

    # Остальные герои (добавлено, чтобы закуп не падал в «support» по умолчанию)
    "Abaddon": "support",
    "Alchemist": "carry_melee",
    "Ancient Apparition": "hard_support",
    "Arc Warden": "carry_ranged",
    "Batrider": "offlane",
    "Bounty Hunter": "support",
    "Brewmaster": "offlane",
    "Broodmother": "offlane",
    "Clockwerk": "offlane",
    "Dark Willow": "support",
    "Dawnbreaker": "offlane",
    "Disruptor": "hard_support",
    "Dragon Knight": "offlane",
    "Earth Spirit": "support",
    "Earthshaker": "support",
    "Elder Titan": "support",
    "Enchantress": "support",
    "Enigma": "offlane",
    "Grimstroke": "support",
    "Hoodwink": "support",
    "Huskar": "carry_ranged",
    "Keeper of the Light": "support",
    "Kez": "carry_melee",
    "Kunkka": "offlane",
    "Largo": "support",
    "Lich": "hard_support",
    "Lone Druid": "carry_ranged",
    "Magnus": "offlane",
    "Mirana": "support",
    "Muerta": "carry_ranged",
    "Naga Siren": "carry_melee",
    "Nature's Prophet": "offlane",
    "Necrophos": "offlane",
    "Nyx Assassin": "support",
    "Omniknight": "support",
    "Pangolier": "offlane",
    "Phantom Lancer": "carry_melee",
    "Phoenix": "support",
    "Primal Beast": "offlane",
    "Pudge": "offlane",
    "Razor": "carry_ranged",
    "Riki": "carry_melee",
    "Ring Master": "support",
    "Rubick": "support",
    "Slardar": "offlane",
    "Spectre": "carry_melee",
    "Spirit Breaker": "support",
    "Techies": "support",
    "Treant Protector": "support",
    "Tusk": "support",
    "Undying": "support",
    "Vengeful Spirit": "support",
    "Venomancer": "support",
    "Viper": "carry_ranged",
    "Weaver": "carry_ranged",
}


def get_starting_items(hero_name):
    role = HERO_ROLES.get(hero_name, "support")
    return list(STARTING_ITEMS.get(role, STARTING_ITEMS["support"]))