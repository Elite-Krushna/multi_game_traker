import os
import json
import time
import math
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import threading
from datetime import datetime
from pathlib import Path

# ── Where game stat files live ─────────────────────────────────────────────
STATS_DIR = Path(__file__).parent / "game_stats"
STATS_DIR.mkdir(exist_ok=True)


# =============================================================================
#  ACHIEVEMENT  (your original class — kept identical, just one extra field)
# =============================================================================
class Achievement:
    def __init__(self, name, description, category, target_val, condition_func):
        self.name          = name
        self.description   = description
        self.category      = category      # stat key used for progress display
        self.target_val    = target_val
        self.condition_func = condition_func
        self.unlocked      = False
        self.unlock_time   = None          # NEW: timestamp when unlocked

    def reset(self):
        """Reset for a fresh session."""
        self.unlocked    = False
        self.unlock_time = None


# =============================================================================
#  GAME DEFINITION  —  bundles parser + achievements + display config
# =============================================================================
class GameDefinition:
    def __init__(self, game_id, name, icon, color,
                 stat_keys, display_names,
                 achievements, parser_class, stats_path):
        self.game_id      = game_id
        self.name         = name
        self.icon         = icon
        self.color        = color          # accent color for this game
        self.stat_keys    = stat_keys      # list of stat keys to display
        self.display_names = display_names  # human-readable labels
        self.achievements  = achievements
        self.parser_class  = parser_class
        self.stats_path    = stats_path
        self.current_stats = {}
        self.last_mtime    = 0

    @property
    def unlocked_count(self):
        return sum(1 for a in self.achievements if a.unlocked)

    @property
    def completion_pct(self):
        if not self.achievements:
            return 0
        return round(self.unlocked_count / len(self.achievements) * 100)


# =============================================================================
#  PARSERS  —  one per game, same interface: parse_stats(filepath) -> dict
# =============================================================================

# ── 1. Minecraft (your original parser, kept exactly) ─────────────────────
class MinecraftParser:
    @staticmethod
    def parse_stats(filepath):
        try:
            with open(filepath, 'r') as f:
                data = json.load(f)
        except Exception:
            return None

        stats   = data.get("stats", {})
        custom  = stats.get("minecraft:custom", {})
        mined   = stats.get("minecraft:mined", {})
        crafted = stats.get("minecraft:crafted", {})
        killed  = stats.get("minecraft:killed", {})

        mob_kills    = custom.get("minecraft:mob_kills", 0)
        player_kills = custom.get("minecraft:player_kills", 0)
        deaths       = custom.get("minecraft:deaths", 0)

        distance_cm   = sum(v for k, v in custom.items() if k.endswith("_one_cm"))
        distance_walked = distance_cm // 100

        blocks_mined  = sum(mined.values())
        items_crafted = sum(crafted.values())

        play_time_ticks = custom.get("minecraft:play_time", 0)
        time_played_min = (play_time_ticks // 20) // 60

        jumps         = custom.get("minecraft:jump", 0)
        damage_dealt  = custom.get("minecraft:damage_dealt", 0) // 10
        fish_caught   = custom.get("minecraft:fish_caught", 0)
        sleep_count   = custom.get("minecraft:sleep_in_bed", 0)
        traded        = custom.get("minecraft:traded_with_villager", 0)

        return {
            "mob_kills":      mob_kills,
            "player_kills":   player_kills,
            "deaths":         deaths,
            "distance_walked":distance_walked,
            "blocks_mined":   blocks_mined,
            "items_crafted":  items_crafted,
            "time_played":    time_played_min,
            "jumps":          jumps,
            "damage_dealt":   damage_dealt,
            "fish_caught":    fish_caught,
            "sleep_count":    sleep_count,
            "villager_trades":traded,
        }


# ── 2. Hill Climb Racing parser ────────────────────────────────────────────
#  hill_climb_stats.json format (write this from your game or use the demo):
#  {
#    "distance_m": 12400,
#    "coins_collected": 3800,
#    "flips": 47,
#    "fuel_used": 1240,
#    "crashes": 12,
#    "vehicles_unlocked": 3,
#    "levels_completed": 7,
#    "total_races": 28,
#    "best_distance_m": 4200,
#    "play_time_min": 95
#  }
class HillClimbParser:
    @staticmethod
    def parse_stats(filepath):
        try:
            with open(filepath, 'r') as f:
                return json.load(f)
        except Exception:
            return None


# ── 3. Auto Drive parser ───────────────────────────────────────────────────
#  auto_drive_stats.json format:
#  {
#    "km_driven": 842,
#    "obstacles_avoided": 234,
#    "crashes": 18,
#    "max_speed_kmh": 187,
#    "fuel_collected": 56,
#    "levels_cleared": 12,
#    "near_misses": 89,
#    "total_races": 41,
#    "play_time_min": 210
#  }
class AutoDriveParser:
    @staticmethod
    def parse_stats(filepath):
        try:
            with open(filepath, 'r') as f:
                return json.load(f)
        except Exception:
            return None


# ── 4. Snake.py parser ────────────────────────────────────────────────────
#  snake_stats.json — written automatically by snake_game.py
#  {
#    "high_score": 18,
#    "total_food_eaten": 143,
#    "games_played": 24,
#    "total_score": 412,
#    "max_length": 22,
#    "deaths": 24,
#    "play_time_min": 55
#  }
class SnakeParser:
    @staticmethod
    def parse_stats(filepath):
        try:
            with open(filepath, 'r') as f:
                return json.load(f)
        except Exception:
            return None


# ── 5. Dungeon Quest parser ───────────────────────────────────────────────
#  dungeon_stats.json — written by dungeon_quest.py
#  {
#    "enemies_killed": 312,
#    "dungeons_cleared": 8,
#    "gold_collected": 4800,
#    "items_looted": 67,
#    "deaths": 14,
#    "level_reached": 12,
#    "spells_cast": 188,
#    "bosses_defeated": 3,
#    "play_time_min": 180
#  }
class DungeonParser:
    @staticmethod
    def parse_stats(filepath):
        try:
            with open(filepath, 'r') as f:
                return json.load(f)
        except Exception:
            return None


# =============================================================================
#  ACHIEVEMENT DEFINITIONS  —  same lambda pattern as your original
# =============================================================================

def minecraft_achievements():
    s = lambda k, n=None: (lambda stats: stats.get(k, 0) >= n)  # shorthand
    return [
        # ── Combat ────────────────────────────────
        Achievement("First Blood",    "Kill 1 mob",          "mob_kills",       1,    lambda s: s.get("mob_kills",0) >= 1),
        Achievement("Hunter",         "Kill 10 mobs",        "mob_kills",       10,   lambda s: s.get("mob_kills",0) >= 10),
        Achievement("Slayer",         "Kill 50 mobs",        "mob_kills",       50,   lambda s: s.get("mob_kills",0) >= 50),
        Achievement("Warlord",        "Kill 500 mobs",       "mob_kills",       500,  lambda s: s.get("mob_kills",0) >= 500),
        Achievement("Pacifist",       "0 kills, 30 min play","mob_kills",       0,    lambda s: s.get("mob_kills",0) == 0 and s.get("time_played",0) >= 30),
        Achievement("PvP Killer",     "Kill a player",       "player_kills",    1,    lambda s: s.get("player_kills",0) >= 1),
        # ── Survival ──────────────────────────────
        Achievement("First Death",    "Die once",            "deaths",          1,    lambda s: s.get("deaths",0) >= 1),
        Achievement("Tenacious",      "Die 10 times",        "deaths",          10,   lambda s: s.get("deaths",0) >= 10),
        Achievement("Immortal",       "100 kills, 0 deaths", "mob_kills",       0,    lambda s: s.get("mob_kills",0) >= 100 and s.get("deaths",0) == 0),
        Achievement("Iron Guts",      "Survive 2 hours",     "time_played",     120,  lambda s: s.get("time_played",0) >= 120),
        # ── Exploration ───────────────────────────
        Achievement("First Steps",    "Walk 100 blocks",     "distance_walked", 100,  lambda s: s.get("distance_walked",0) >= 100),
        Achievement("Explorer",       "Walk 1000 blocks",    "distance_walked", 1000, lambda s: s.get("distance_walked",0) >= 1000),
        Achievement("Marathon",       "Walk 5000 blocks",    "distance_walked", 5000, lambda s: s.get("distance_walked",0) >= 5000),
        Achievement("Globetrotter",   "Walk 20000 blocks",   "distance_walked", 20000,lambda s: s.get("distance_walked",0) >= 20000),
        Achievement("Jump Fanatic",   "Jump 500 times",      "jumps",           500,  lambda s: s.get("jumps",0) >= 500),
        # ── Crafting / Mining ─────────────────────
        Achievement("Puncher",        "Mine 10 blocks",      "blocks_mined",    10,   lambda s: s.get("blocks_mined",0) >= 10),
        Achievement("Miner",          "Mine 100 blocks",     "blocks_mined",    100,  lambda s: s.get("blocks_mined",0) >= 100),
        Achievement("Deep Delver",    "Mine 1000 blocks",    "blocks_mined",    1000, lambda s: s.get("blocks_mined",0) >= 1000),
        Achievement("First Craft",    "Craft 1 item",        "items_crafted",   1,    lambda s: s.get("items_crafted",0) >= 1),
        Achievement("Crafter",        "Craft 20 items",      "items_crafted",   20,   lambda s: s.get("items_crafted",0) >= 20),
        # ── Misc ──────────────────────────────────
        Achievement("Fisherman",      "Catch 5 fish",        "fish_caught",     5,    lambda s: s.get("fish_caught",0) >= 5),
        Achievement("Sleepyhead",     "Sleep 7 times",       "sleep_count",     7,    lambda s: s.get("sleep_count",0) >= 7),
        Achievement("Merchant",       "Trade with villager", "villager_trades", 1,    lambda s: s.get("villager_trades",0) >= 1),
        Achievement("Veteran",        "Play 60 minutes",     "time_played",     60,   lambda s: s.get("time_played",0) >= 60),
        Achievement("Veteran II",     "Play 5 hours",        "time_played",     300,  lambda s: s.get("time_played",0) >= 300),
    ]


def hill_climb_achievements():
    return [
        Achievement("First Race",     "Complete 1 race",             "total_races",      1,    lambda s: s.get("total_races",0) >= 1),
        Achievement("Road Tripper",   "Drive 1 km total",            "distance_m",       1000, lambda s: s.get("distance_m",0) >= 1000),
        Achievement("Long Hauler",    "Drive 10 km total",           "distance_m",       10000,lambda s: s.get("distance_m",0) >= 10000),
        Achievement("Marathoner",     "Drive 50 km total",           "distance_m",       50000,lambda s: s.get("distance_m",0) >= 50000),
        Achievement("Coin Collector", "Collect 500 coins",           "coins_collected",  500,  lambda s: s.get("coins_collected",0) >= 500),
        Achievement("Rich Driver",    "Collect 5000 coins",          "coins_collected",  5000, lambda s: s.get("coins_collected",0) >= 5000),
        Achievement("Flipper",        "Do 10 flips",                 "flips",            10,   lambda s: s.get("flips",0) >= 10),
        Achievement("Acrobat",        "Do 100 flips",                "flips",            100,  lambda s: s.get("flips",0) >= 100),
        Achievement("Crash Test",     "Crash 5 times",               "crashes",          5,    lambda s: s.get("crashes",0) >= 5),
        Achievement("Survivor",       "5 races without crashing",    "crashes",          0,    lambda s: s.get("total_races",0) >= 5 and s.get("crashes",0) == 0),
        Achievement("Garage Starter", "Unlock 2 vehicles",           "vehicles_unlocked",2,    lambda s: s.get("vehicles_unlocked",0) >= 2),
        Achievement("Collector",      "Unlock 5 vehicles",           "vehicles_unlocked",5,    lambda s: s.get("vehicles_unlocked",0) >= 5),
        Achievement("Level Up",       "Complete 5 levels",           "levels_completed", 5,    lambda s: s.get("levels_completed",0) >= 5),
        Achievement("Champion",       "Complete 15 levels",          "levels_completed", 15,   lambda s: s.get("levels_completed",0) >= 15),
        Achievement("Best of Best",   "Single run > 1 km",           "best_distance_m",  1000, lambda s: s.get("best_distance_m",0) >= 1000),
        Achievement("Mega Run",       "Single run > 3 km",           "best_distance_m",  3000, lambda s: s.get("best_distance_m",0) >= 3000),
        Achievement("Fuel Hoarder",   "Use 500 fuel",                "fuel_used",        500,  lambda s: s.get("fuel_used",0) >= 500),
        Achievement("Veteran Racer",  "Play 1 hour",                 "play_time_min",    60,   lambda s: s.get("play_time_min",0) >= 60),
        Achievement("Dedicated",      "Play 3 hours",                "play_time_min",    180,  lambda s: s.get("play_time_min",0) >= 180),
        Achievement("Competitor",     "Play 25 races",               "total_races",      25,   lambda s: s.get("total_races",0) >= 25),
    ]


def auto_drive_achievements():
    return [
        Achievement("First Drive",    "Drive for the first time",    "km_driven",        1,    lambda s: s.get("km_driven",0) >= 1),
        Achievement("City Cruiser",   "Drive 50 km",                 "km_driven",        50,   lambda s: s.get("km_driven",0) >= 50),
        Achievement("Highway Star",   "Drive 500 km",                "km_driven",        500,  lambda s: s.get("km_driven",0) >= 500),
        Achievement("Cross Country",  "Drive 2000 km",               "km_driven",        2000, lambda s: s.get("km_driven",0) >= 2000),
        Achievement("Dodger",         "Avoid 10 obstacles",          "obstacles_avoided",10,   lambda s: s.get("obstacles_avoided",0) >= 10),
        Achievement("Matrix Mode",    "Avoid 100 obstacles",         "obstacles_avoided",100,  lambda s: s.get("obstacles_avoided",0) >= 100),
        Achievement("Ghost Driver",   "Avoid 500 obstacles",         "obstacles_avoided",500,  lambda s: s.get("obstacles_avoided",0) >= 500),
        Achievement("Fender Bender",  "Crash once",                  "crashes",          1,    lambda s: s.get("crashes",0) >= 1),
        Achievement("Speed Demon",    "Reach 150 km/h",              "max_speed_kmh",    150,  lambda s: s.get("max_speed_kmh",0) >= 150),
        Achievement("Top Speed",      "Reach 200 km/h",              "max_speed_kmh",    200,  lambda s: s.get("max_speed_kmh",0) >= 200),
        Achievement("Fueled Up",      "Collect 20 fuel pickups",     "fuel_collected",   20,   lambda s: s.get("fuel_collected",0) >= 20),
        Achievement("Stage Clearer",  "Clear 5 levels",              "levels_cleared",   5,    lambda s: s.get("levels_cleared",0) >= 5),
        Achievement("Pro Driver",     "Clear 20 levels",             "levels_cleared",   20,   lambda s: s.get("levels_cleared",0) >= 20),
        Achievement("Near Miss x10",  "10 near misses",              "near_misses",      10,   lambda s: s.get("near_misses",0) >= 10),
        Achievement("Adrenaline",     "50 near misses",              "near_misses",      50,   lambda s: s.get("near_misses",0) >= 50),
        Achievement("Racer",          "Complete 10 races",           "total_races",      10,   lambda s: s.get("total_races",0) >= 10),
        Achievement("Veteran Driver", "Play 30 minutes",             "play_time_min",    30,   lambda s: s.get("play_time_min",0) >= 30),
        Achievement("Pro Veteran",    "Play 3 hours",                "play_time_min",    180,  lambda s: s.get("play_time_min",0) >= 180),
        Achievement("No Crash Run",   "10 races, 0 crashes",         "crashes",          0,    lambda s: s.get("total_races",0) >= 10 and s.get("crashes",0) == 0),
        Achievement("Perfect Drive",  "50 obstacles, 0 crashes",     "obstacles_avoided",50,   lambda s: s.get("obstacles_avoided",0) >= 50 and s.get("crashes",0) == 0),
    ]


def snake_achievements():
    return [
        Achievement("First Game",     "Play Snake once",             "games_played",     1,    lambda s: s.get("games_played",0) >= 1),
        Achievement("Snack Time",     "Eat 5 food",                  "total_food_eaten", 5,    lambda s: s.get("total_food_eaten",0) >= 5),
        Achievement("Hungry Snake",   "Eat 50 food",                 "total_food_eaten", 50,   lambda s: s.get("total_food_eaten",0) >= 50),
        Achievement("Food Chain",     "Eat 200 food total",          "total_food_eaten", 200,  lambda s: s.get("total_food_eaten",0) >= 200),
        Achievement("Score 10",       "Score 10 in one game",        "high_score",       10,   lambda s: s.get("high_score",0) >= 10),
        Achievement("Score 20",       "Score 20 in one game",        "high_score",       20,   lambda s: s.get("high_score",0) >= 20),
        Achievement("Score 50",       "Score 50 in one game",        "high_score",       50,   lambda s: s.get("high_score",0) >= 50),
        Achievement("Long Boi",       "Reach length 15",             "max_length",       15,   lambda s: s.get("max_length",0) >= 15),
        Achievement("Mega Snake",     "Reach length 30",             "max_length",       30,   lambda s: s.get("max_length",0) >= 30),
        Achievement("Died Once",      "Die once",                    "deaths",           1,    lambda s: s.get("deaths",0) >= 1),
        Achievement("Persistent",     "Play 10 games",               "games_played",     10,   lambda s: s.get("games_played",0) >= 10),
        Achievement("Grinder",        "Play 50 games",               "games_played",     50,   lambda s: s.get("games_played",0) >= 50),
        Achievement("Total 100",      "Score 100 total across games","total_score",      100,  lambda s: s.get("total_score",0) >= 100),
        Achievement("Total 500",      "Score 500 total",             "total_score",      500,  lambda s: s.get("total_score",0) >= 500),
        Achievement("Snake Veteran",  "Play 30 minutes",             "play_time_min",    30,   lambda s: s.get("play_time_min",0) >= 30),
    ]


def dungeon_achievements():
    return [
        Achievement("First Kill",     "Kill 1 enemy",                "enemies_killed",   1,    lambda s: s.get("enemies_killed",0) >= 1),
        Achievement("Warrior",        "Kill 50 enemies",             "enemies_killed",   50,   lambda s: s.get("enemies_killed",0) >= 50),
        Achievement("Slayer",         "Kill 200 enemies",            "enemies_killed",   200,  lambda s: s.get("enemies_killed",0) >= 200),
        Achievement("Dungeon Diver",  "Clear 1 dungeon",             "dungeons_cleared", 1,    lambda s: s.get("dungeons_cleared",0) >= 1),
        Achievement("Explorer",       "Clear 5 dungeons",            "dungeons_cleared", 5,    lambda s: s.get("dungeons_cleared",0) >= 5),
        Achievement("Gold Rush",      "Collect 100 gold",            "gold_collected",   100,  lambda s: s.get("gold_collected",0) >= 100),
        Achievement("Millionaire",    "Collect 5000 gold",           "gold_collected",   5000, lambda s: s.get("gold_collected",0) >= 5000),
        Achievement("Looter",         "Loot 10 items",               "items_looted",     10,   lambda s: s.get("items_looted",0) >= 10),
        Achievement("First Death",    "Die once",                    "deaths",           1,    lambda s: s.get("deaths",0) >= 1),
        Achievement("Tough Cookie",   "Reach level 5",               "level_reached",    5,    lambda s: s.get("level_reached",0) >= 5),
        Achievement("Master",         "Reach level 10",              "level_reached",    10,   lambda s: s.get("level_reached",0) >= 10),
        Achievement("Mage",           "Cast 50 spells",              "spells_cast",      50,   lambda s: s.get("spells_cast",0) >= 50),
        Achievement("Archmage",       "Cast 200 spells",             "spells_cast",      200,  lambda s: s.get("spells_cast",0) >= 200),
        Achievement("Boss Hunter",    "Defeat 1 boss",               "bosses_defeated",  1,    lambda s: s.get("bosses_defeated",0) >= 1),
        Achievement("Boss Slayer",    "Defeat 5 bosses",             "bosses_defeated",  5,    lambda s: s.get("bosses_defeated",0) >= 5),
        Achievement("Speedrunner",    "Clear dungeon in under 5 min","dungeons_cleared", 1,    lambda s: s.get("dungeons_cleared",0) >= 1),  # simplified
        Achievement("Immortal",       "Clear dungeon, 0 deaths",     "deaths",           0,    lambda s: s.get("dungeons_cleared",0) >= 1 and s.get("deaths",0) == 0),
        Achievement("Veteran",        "Play 1 hour",                 "play_time_min",    60,   lambda s: s.get("play_time_min",0) >= 60),
        Achievement("Dedicated",      "Play 3 hours",                "play_time_min",    180,  lambda s: s.get("play_time_min",0) >= 180),
        Achievement("All Clear",      "Clear 10 dungeons",           "dungeons_cleared", 10,   lambda s: s.get("dungeons_cleared",0) >= 10),
    ]


# =============================================================================
#  GAME CATALOG  —  add your own game here by following this pattern
# =============================================================================
def build_game_catalog(mc_stats_path: str) -> list:
    """Build the list of all GameDefinition objects."""

    # Helper to expand env vars in paths
    def p(path): return str(STATS_DIR / path)

    return [
        GameDefinition(
            game_id    = "minecraft",
            name       = "Minecraft",
            icon       = "⛏",
            color      = "#5cb85c",         # green
            stat_keys  = ["mob_kills","player_kills","deaths","distance_walked",
                          "blocks_mined","items_crafted","time_played",
                          "jumps","fish_caught","sleep_count"],
            display_names = ["Mob Kills","Player Kills","Deaths","Distance (blocks)",
                             "Blocks Mined","Items Crafted","Time (min)",
                             "Jumps","Fish Caught","Times Slept"],
            achievements   = minecraft_achievements(),
            parser_class   = MinecraftParser,
            stats_path     = os.path.expandvars(mc_stats_path),
        ),
        GameDefinition(
            game_id    = "hill_climb",
            name       = "Hill Climb Racing",
            icon       = "🏎",
            color      = "#f0ad4e",         # orange
            stat_keys  = ["distance_m","coins_collected","flips","crashes",
                          "vehicles_unlocked","levels_completed","play_time_min"],
            display_names = ["Distance (m)","Coins","Flips","Crashes",
                             "Vehicles","Levels Done","Time (min)"],
            achievements   = hill_climb_achievements(),
            parser_class   = HillClimbParser,
            stats_path     = p("hill_climb_stats.json"),
        ),
        GameDefinition(
            game_id    = "auto_drive",
            name       = "Auto Drive",
            icon       = "🚗",
            color      = "#5bc0de",         # cyan
            stat_keys  = ["km_driven","obstacles_avoided","crashes",
                          "max_speed_kmh","levels_cleared","play_time_min"],
            display_names = ["KM Driven","Obstacles Avoided","Crashes",
                             "Max Speed (km/h)","Levels Cleared","Time (min)"],
            achievements   = auto_drive_achievements(),
            parser_class   = AutoDriveParser,
            stats_path     = p("auto_drive_stats.json"),
        ),
        GameDefinition(
            game_id    = "snake",
            name       = "Snake.py",
            icon       = "🐍",
            color      = "#9b59b6",         # purple
            stat_keys  = ["high_score","total_food_eaten","games_played",
                          "max_length","deaths","play_time_min"],
            display_names = ["High Score","Food Eaten","Games Played",
                             "Max Length","Deaths","Time (min)"],
            achievements   = snake_achievements(),
            parser_class   = SnakeParser,
            stats_path     = p("snake_stats.json"),
        ),
        GameDefinition(
            game_id    = "dungeon",
            name       = "Dungeon Quest",
            icon       = "⚔",
            color      = "#e74c3c",         # red
            stat_keys  = ["enemies_killed","dungeons_cleared","gold_collected",
                          "items_looted","level_reached","bosses_defeated","play_time_min"],
            display_names = ["Enemies Killed","Dungeons Cleared","Gold",
                             "Items Looted","Level","Bosses Beaten","Time (min)"],
            achievements   = dungeon_achievements(),
            parser_class   = DungeonParser,
            stats_path     = p("dungeon_stats.json"),
        ),
    ]


# =============================================================================
#  DEMO STAT WRITER  —  creates placeholder JSON files so the tracker
#  shows something even without real games running
# =============================================================================
def create_demo_stats():
    """Write demo stats files if they don't exist yet."""
    demos = {
        "hill_climb_stats.json": {
            "distance_m": 3400, "coins_collected": 870, "flips": 23,
            "fuel_used": 340, "crashes": 4, "vehicles_unlocked": 2,
            "levels_completed": 6, "total_races": 14,
            "best_distance_m": 1800, "play_time_min": 42
        },
        "auto_drive_stats.json": {
            "km_driven": 128, "obstacles_avoided": 67, "crashes": 3,
            "max_speed_kmh": 163, "fuel_collected": 18, "levels_cleared": 8,
            "near_misses": 21, "total_races": 19, "play_time_min": 55
        },
        "snake_stats.json": {
            "high_score": 14, "total_food_eaten": 89, "games_played": 11,
            "total_score": 207, "max_length": 17, "deaths": 11, "play_time_min": 28
        },
        "dungeon_stats.json": {
            "enemies_killed": 87, "dungeons_cleared": 4, "gold_collected": 1240,
            "items_looted": 22, "deaths": 6, "level_reached": 7,
            "spells_cast": 64, "bosses_defeated": 2, "play_time_min": 110
        },
    }
    for filename, data in demos.items():
        path = STATS_DIR / filename
        if not path.exists():
            with open(path, 'w') as f:
                json.dump(data, f, indent=2)
            print(f"[Demo] Created {path}")


# =============================================================================
#  MAIN UI  —  same structure as your TrackerUI, expanded for multi-game
# =============================================================================
class MultiGameTrackerUI:
    # ── Colour palette (matches your original theme) ──────────────────────
    BG        = "#2b2b2b"
    BG2       = "#3c3f41"
    BG3       = "#4a4a4a"
    FG        = "#ffffff"
    FG_DIM    = "#999999"
    GOLD      = "#ffd700"
    GREEN     = "#00ff40"
    RED       = "#ff4444"
    BLUE      = "#5bc0de"

    def __init__(self, root, games: list):
        self.root  = root
        self.games = games                      # list[GameDefinition]
        self.active_game: GameDefinition = games[0]

        self.root.title("🎮 Multi-Game Achievement Tracker")
        self.root.geometry("1100x620")
        self.root.configure(bg=self.BG)
        self.root.minsize(900, 520)

        self._apply_style()
        self._build_ui()

        # One background thread per game — polls every 1 second
        self.running = True
        for game in self.games:
            t = threading.Thread(target=self._poll_loop, args=(game,), daemon=True)
            t.start()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ── ttk style (same as your original) ────────────────────────────────
    def _apply_style(self):
        style = ttk.Style()
        style.theme_use('clam')
        style.configure(".",              background=self.BG,  foreground=self.FG,  font=("Segoe UI", 10))
        style.configure("Treeview",       background=self.BG2, fieldbackground=self.BG2, foreground=self.FG, rowheight=24)
        style.configure("Treeview.Heading", background=self.BG3, foreground=self.FG, font=("Segoe UI", 10, "bold"))
        style.map("Treeview",             background=[("selected", "#1e6a9e")], foreground=[("selected", self.FG)])
        style.configure("TLabel",         background=self.BG,  foreground=self.FG)
        style.configure("TFrame",         background=self.BG)
        style.configure("TLabelframe",    background=self.BG,  foreground=self.FG)
        style.configure("TLabelframe.Label", background=self.BG, foreground=self.GOLD, font=("Segoe UI", 10, "bold"))
        style.configure("TButton",        background=self.BG3, foreground=self.FG, borderwidth=0, focusthickness=0)
        style.map("TButton",              background=[("active", "#5a5a5a")])
        style.configure("Accent.TButton", background="#1e6a9e", foreground=self.FG)
        style.map("Accent.TButton",       background=[("active", "#2980b9")])
        style.configure("TProgressbar",   troughcolor=self.BG3, background="#1e6a9e", thickness=12)

    # ── UI Layout ─────────────────────────────────────────────────────────
    def _build_ui(self):
        # ── Top bar ──────────────────────────────────────────────────────
        topbar = tk.Frame(self.root, bg="#1a1a1a", height=40)
        topbar.pack(fill="x", side="top")
        topbar.pack_propagate(False)

        tk.Label(topbar, text="🎮  Multi-Game Achievement Tracker",
                 bg="#1a1a1a", fg=self.GOLD,
                 font=("Segoe UI", 12, "bold")).pack(side="left", padx=14)

        self._overall_lbl = tk.Label(topbar, text="", bg="#1a1a1a", fg=self.FG_DIM,
                                     font=("Segoe UI", 9))
        self._overall_lbl.pack(side="left", padx=20)

        ttk.Button(topbar, text="📁 Set MC Path",
                   command=self._browse_mc_path).pack(side="right", padx=4, pady=5)
        ttk.Button(topbar, text="📊 Summary",
                   command=self._show_summary).pack(side="right", padx=4, pady=5)

        # ── Main 3-column layout ─────────────────────────────────────────
        main = tk.Frame(self.root, bg=self.BG)
        main.pack(fill="both", expand=True, padx=6, pady=6)

        # ─── COLUMN 1: Game list ─────────────────────────────────────────
        col1 = tk.Frame(main, bg=self.BG2, width=180)
        col1.pack(side="left", fill="y", padx=(0,4))
        col1.pack_propagate(False)

        tk.Label(col1, text="GAMES", bg=self.BG2, fg=self.FG_DIM,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=10, pady=(10,4))

        self._game_buttons = {}
        for game in self.games:
            btn = tk.Button(
                col1, text=f"  {game.icon}  {game.name}",
                bg=self.BG2, fg=self.FG, activebackground=self.BG3,
                activeforeground=self.FG, relief="flat", anchor="w",
                font=("Segoe UI", 10), cursor="hand2",
                command=lambda g=game: self._select_game(g),
            )
            btn.pack(fill="x", padx=4, pady=1)
            self._game_buttons[game.game_id] = btn

        # Overall progress bars per game
        tk.Label(col1, text="", bg=self.BG2).pack(pady=4)
        tk.Label(col1, text="PROGRESS", bg=self.BG2, fg=self.FG_DIM,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=10)

        self._progress_bars = {}
        self._progress_lbls = {}
        for game in self.games:
            fr = tk.Frame(col1, bg=self.BG2)
            fr.pack(fill="x", padx=8, pady=2)
            tk.Label(fr, text=f"{game.icon}", bg=self.BG2, fg=self.FG,
                     font=("Segoe UI", 9), width=2).pack(side="left")
            bar = ttk.Progressbar(fr, style="TProgressbar", length=90, maximum=100)
            bar.pack(side="left", padx=2)
            lbl = tk.Label(fr, text="0%", bg=self.BG2, fg=self.FG_DIM,
                           font=("Segoe UI", 8), width=4)
            lbl.pack(side="left")
            self._progress_bars[game.game_id] = bar
            self._progress_lbls[game.game_id] = lbl

        # Status indicator
        self._status_lbl = tk.Label(col1, text="● Polling",
                                    bg=self.BG2, fg=self.GREEN,
                                    font=("Segoe UI", 8))
        self._status_lbl.pack(side="bottom", pady=8)

        # ─── COLUMN 2: Live stats ─────────────────────────────────────────
        col2 = tk.Frame(main, bg=self.BG)
        col2.pack(side="left", fill="both", expand=False, padx=(0,4))

        self._stats_header = tk.Label(col2,
            text=f"{self.active_game.icon}  Live Stats",
            bg=self.BG, fg=self.GOLD, font=("Segoe UI", 11, "bold"))
        self._stats_header.pack(anchor="w", padx=8, pady=(4,6))

        self._stats_frame = tk.Frame(col2, bg=self.BG2, padx=12, pady=8)
        self._stats_frame.pack(fill="both", expand=True)

        self._stats_labels = {}
        self._rebuild_stats_panel()

        # ─── COLUMN 3: Achievements ───────────────────────────────────────
        col3 = tk.Frame(main, bg=self.BG)
        col3.pack(side="left", fill="both", expand=True)

        ach_header_fr = tk.Frame(col3, bg=self.BG)
        ach_header_fr.pack(fill="x")

        self._ach_header = tk.Label(ach_header_fr,
            text=f"Achievements — {self.active_game.name}",
            bg=self.BG, fg=self.GOLD, font=("Segoe UI", 11, "bold"))
        self._ach_header.pack(side="left", padx=8, pady=(4,6))

        self._ach_count_lbl = tk.Label(ach_header_fr, text="",
            bg=self.BG, fg=self.FG_DIM, font=("Segoe UI", 9))
        self._ach_count_lbl.pack(side="right", padx=8)

        # Search bar
        search_fr = tk.Frame(col3, bg=self.BG)
        search_fr.pack(fill="x", padx=8, pady=(0,4))
        tk.Label(search_fr, text="🔍", bg=self.BG, fg=self.FG_DIM).pack(side="left")
        self._search_var = tk.StringVar()
        self._search_var.trace("w", lambda *_: self._refresh_achievement_list())
        tk.Entry(search_fr, textvariable=self._search_var,
                 bg=self.BG3, fg=self.FG, insertbackground=self.FG,
                 relief="flat", font=("Segoe UI", 10)).pack(side="left", fill="x", expand=True)

        # Treeview
        columns = ("name", "status", "progress", "description")
        self._tree = ttk.Treeview(col3, columns=columns, show="headings", height=20)
        self._tree.heading("name",        text="Achievement")
        self._tree.heading("status",      text="Status")
        self._tree.heading("progress",    text="Progress")
        self._tree.heading("description", text="Description")
        self._tree.column("name",        width=170, minwidth=120)
        self._tree.column("status",      width=95,  anchor="center")
        self._tree.column("progress",    width=110, anchor="center")
        self._tree.column("description", width=230)

        scroll = ttk.Scrollbar(col3, orient="vertical", command=self._tree.yview)
        self._tree.configure(yscrollcommand=scroll.set)
        self._tree.pack(side="left", fill="both", expand=True, padx=(8,0))
        scroll.pack(side="right", fill="y")

        # Row colours — same as your original
        self._tree.tag_configure("unlocked", foreground=self.GREEN,
                                  font=("Segoe UI", 10, "bold"))
        self._tree.tag_configure("locked",   foreground=self.FG_DIM)

        # First render
        self._select_game(self.active_game)
        self._update_overall_label()

    # ── Stats panel rebuild (called when switching games) ─────────────────
    def _rebuild_stats_panel(self):
        for w in self._stats_frame.winfo_children():
            w.destroy()
        self._stats_labels.clear()

        game = self.active_game
        for i, (key, label) in enumerate(zip(game.stat_keys, game.display_names)):
            tk.Label(self._stats_frame, text=label + ":",
                     bg=self.BG2, fg=self.FG_DIM,
                     font=("Segoe UI", 10, "bold"),
                     anchor="w", width=20).grid(row=i, column=0, sticky="w", pady=3)
            val = tk.Label(self._stats_frame,
                           text=str(game.current_stats.get(key, 0)),
                           bg=self.BG2, fg=game.color,
                           font=("Segoe UI", 10, "bold"), anchor="w", width=12)
            val.grid(row=i, column=1, sticky="w", padx=8)
            self._stats_labels[key] = val

    # ── Game selector ─────────────────────────────────────────────────────
    def _select_game(self, game: GameDefinition):
        # Un-highlight previous button
        for gid, btn in self._game_buttons.items():
            btn.configure(bg=self.BG2)

        self.active_game = game
        self._game_buttons[game.game_id].configure(bg=self.BG3)

        self._stats_header.config(text=f"{game.icon}  Live Stats — {game.name}",
                                  fg=game.color)
        self._ach_header.config(text=f"Achievements — {game.name}")
        self._rebuild_stats_panel()
        self._refresh_achievement_list()

    # ── Achievement treeview refresh ──────────────────────────────────────
    def _refresh_achievement_list(self):
        for item in self._tree.get_children():
            self._tree.delete(item)

        game  = self.active_game
        query = self._search_var.get().lower()

        for ach in game.achievements:
            if query and query not in ach.name.lower() and query not in ach.description.lower():
                continue

            status = "🔓 Unlocked" if ach.unlocked else "🔒 Locked"
            tag    = "unlocked" if ach.unlocked else "locked"

            if ach.unlocked:
                progress_txt = "✓ Completed"
            elif ach.target_val > 0:
                curr = game.current_stats.get(ach.category, 0)
                pct  = min(100, int(curr / ach.target_val * 100))
                progress_txt = f"{curr} / {ach.target_val}  ({pct}%)"
            else:
                progress_txt = "— condition"

            self._tree.insert("", tk.END,
                              values=(ach.name, status, progress_txt, ach.description),
                              tags=(tag,))

        unlocked = game.unlocked_count
        total    = len(game.achievements)
        self._ach_count_lbl.config(
            text=f"{unlocked} / {total} unlocked ({game.completion_pct}%)")

    # ── Stat panel update (called on main thread via root.after) ──────────
    def _update_stats_panel(self):
        game = self.active_game
        for key, label in self._stats_labels.items():
            label.config(text=str(game.current_stats.get(key, 0)))
        self._refresh_achievement_list()

    # ── Progress sidebar update ───────────────────────────────────────────
    def _update_sidebar_progress(self):
        for game in self.games:
            pct = game.completion_pct
            self._progress_bars[game.game_id]["value"] = pct
            self._progress_lbls[game.game_id].config(text=f"{pct}%")
        self._update_overall_label()

    def _update_overall_label(self):
        total_ach = sum(len(g.achievements) for g in self.games)
        total_unl = sum(g.unlocked_count    for g in self.games)
        pct = round(total_unl / total_ach * 100) if total_ach else 0
        self._overall_lbl.config(
            text=f"Overall: {total_unl}/{total_ach} achievements  ({pct}%)")

    # ── Background poll loop — same pattern as your original ──────────────
    def _poll_loop(self, game: GameDefinition):
        """Runs in a daemon thread; polls every 1 second."""
        while self.running:
            try:
                path = game.stats_path
                if os.path.exists(path):
                    mtime = os.path.getmtime(path)
                    if mtime > game.last_mtime:
                        game.last_mtime = mtime
                        stats = game.parser_class.parse_stats(path)
                        if stats:
                            game.current_stats = stats
                            self._check_achievements(game)
                            # Schedule UI update on main thread (safe!)
                            if game is self.active_game:
                                self.root.after(0, self._update_stats_panel)
                            self.root.after(0, self._update_sidebar_progress)
                # else: file doesn't exist yet — silent skip
            except Exception as e:
                print(f"[{game.name}] Poll error: {e}")
            time.sleep(1)

    # ── Achievement checking — same logic as your original ─────────────────
    def _check_achievements(self, game: GameDefinition):
        for ach in game.achievements:
            if not ach.unlocked and ach.condition_func(game.current_stats):
                ach.unlocked    = True
                ach.unlock_time = datetime.now().strftime("%H:%M:%S")
                # Show popup on main thread
                self.root.after(0, self._show_unlock_popup, game, ach)

    # ── Unlock popup (improved version of your original) ─────────────────
    def _show_unlock_popup(self, game: GameDefinition, ach: Achievement):
        print(f"🏆 [{game.name}] Achievement Unlocked: {ach.name} — {ach.description}")

        popup = tk.Toplevel(self.root)
        popup.overrideredirect(True)           # no title bar
        popup.attributes("-topmost", True)
        popup.configure(bg="#1a1a1a")

        # Position: bottom-right of screen
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        w, h = 320, 90
        popup.geometry(f"{w}x{h}+{sw-w-20}+{sh-h-60}")

        # Coloured left border
        tk.Frame(popup, bg=game.color, width=5).pack(side="left", fill="y")

        content = tk.Frame(popup, bg="#1a1a1a", padx=10)
        content.pack(side="left", fill="both", expand=True)

        tk.Label(content, text="🏆  Achievement Unlocked!",
                 bg="#1a1a1a", fg=self.GOLD,
                 font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(10,2))
        tk.Label(content, text=f"{game.icon}  {ach.name}",
                 bg="#1a1a1a", fg=game.color,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w")
        tk.Label(content, text=f"  {ach.description}",
                 bg="#1a1a1a", fg=self.FG_DIM,
                 font=("Segoe UI", 9)).pack(anchor="w")

        popup.after(3500, popup.destroy)

    # ── Browse for MC stats file ───────────────────────────────────────────
    def _browse_mc_path(self):
        path = filedialog.askopenfilename(
            title="Select Minecraft stats JSON",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            initialdir=os.path.expandvars(r"%APPDATA%\.minecraft\saves"),
        )
        if path:
            mc_game = next((g for g in self.games if g.game_id == "minecraft"), None)
            if mc_game:
                mc_game.stats_path   = path
                mc_game.last_mtime   = 0      # force re-read
                mc_game.current_stats = {}
                messagebox.showinfo("Path Set",
                    f"Minecraft stats path updated:\n{path}")

    # ── Summary window ────────────────────────────────────────────────────
    def _show_summary(self):
        win = tk.Toplevel(self.root)
        win.title("📊 Session Summary")
        win.configure(bg=self.BG)
        win.geometry("520x460")
        win.resizable(False, False)

        tk.Label(win, text="📊  Session Summary", bg=self.BG, fg=self.GOLD,
                 font=("Segoe UI", 14, "bold")).pack(pady=12)

        for game in self.games:
            fr = tk.Frame(win, bg=self.BG2, padx=12, pady=8)
            fr.pack(fill="x", padx=16, pady=4)

            tk.Label(fr, text=f"{game.icon}  {game.name}",
                     bg=self.BG2, fg=game.color,
                     font=("Segoe UI", 11, "bold")).pack(anchor="w")

            unlocked  = game.unlocked_count
            total     = len(game.achievements)
            bar_width = int(unlocked / total * 30) if total else 0
            bar       = "█" * bar_width + "░" * (30 - bar_width)
            pct       = game.completion_pct

            tk.Label(fr, text=f"  {bar}  {unlocked}/{total}  ({pct}%)",
                     bg=self.BG2, fg=self.FG_DIM,
                     font=("Courier New", 9)).pack(anchor="w")

            if unlocked:
                recently = [a.name for a in game.achievements
                            if a.unlocked][-3:]
                tk.Label(fr, text="  Last unlocked: " + ", ".join(recently),
                         bg=self.BG2, fg=self.GREEN,
                         font=("Segoe UI", 8)).pack(anchor="w")

        # Overall total
        total_ach = sum(len(g.achievements) for g in self.games)
        total_unl = sum(g.unlocked_count    for g in self.games)
        pct_all   = round(total_unl / total_ach * 100) if total_ach else 0

        tk.Label(win, text=f"Overall: {total_unl} / {total_ach}  ({pct_all}%)",
                 bg=self.BG, fg=self.FG,
                 font=("Segoe UI", 12, "bold")).pack(pady=12)

    # ── Close handler — same as your original ────────────────────────────
    def _on_close(self):
        self.running = False
        print("\n" + "="*50)
        print("  SESSION SUMMARY")
        print("="*50)
        for game in self.games:
            unlocked = [a.name for a in game.achievements if a.unlocked]
            print(f"\n{game.icon}  {game.name}: {len(unlocked)}/{len(game.achievements)}")
            for name in unlocked:
                print(f"    ✓ {name}")
        print("="*50)
        self.root.destroy()


# =============================================================================
#  ENTRY POINT
# =============================================================================
if __name__ == "__main__":

    # ── YOUR Minecraft stats path ─────────────────────────────────────────
    #  Change this to your own path. Use %USERPROFILE% or hardcode it.
    #
    #  Example (Windows):
    #    r"C:\Users\Krushna\AppData\Roaming\.minecraft\saves\New World\stats\ee38384d-3e3a-49d0-bd8d-414680402c1b.json"
    #
    #  Tip: Use the "📁 Set MC Path" button in the app to change it live.

    MC_STATS_PATH = r"C:\Users\Krushna\AppData\Roaming\.minecraft\saves\New World\stats\ee38384d-3e3a-49d0-bd8d-414680402c1b.json"

    # ── Create demo files for non-Minecraft games ─────────────────────────
    create_demo_stats()

    # ── Build game catalog ────────────────────────────────────────────────
    games = build_game_catalog(MC_STATS_PATH)

    # ── Launch UI ─────────────────────────────────────────────────────────
    from login_ui import LoginWindow

def start_app(username):
    root = tk.Tk()
    root.title(f"Welcome {username}")
    app = MultiGameTrackerUI(root, games)
    root.mainloop()

# Start with login window
login_root = tk.Tk()
LoginWindow(login_root, start_app)
login_root.mainloop()