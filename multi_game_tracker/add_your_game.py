# =============================================================================
#  add_your_game.py  —  Template + Demo Simulators
#
#  This file shows HOW any game can feed stats into multi_tracker.py.
#  It also contains live simulators for Hill Climb Racing and Auto Drive
#  so you can see the tracker updating in real-time without the actual game.
#
#  Run:
#    python add_your_game.py --hill       Simulates Hill Climb stats
#    python add_your_game.py --auto       Simulates Auto Drive stats
#    python add_your_game.py --all        Simulates all demo games
# =============================================================================

import json
import time
import random
import argparse
from pathlib import Path

STATS_DIR = Path(__file__).parent / "game_stats"
STATS_DIR.mkdir(exist_ok=True)


# =============================================================================
#  HOW IT WORKS  (read this!)
# =============================================================================
#
#  multi_tracker.py polls a JSON file for each game every 1 second.
#  The file format is just a flat dictionary: { "stat_key": value, ... }
#
#  To hook YOUR game:
#    Step 1: Inside your game code, import json + pathlib
#    Step 2: Whenever a stat changes, write the JSON file:
#
#            stats = {
#                "score": current_score,
#                "lives": remaining_lives,
#                "level": current_level,
#                # ... whatever stats your game has
#            }
#            with open("game_stats/my_game_stats.json", "w") as f:
#                json.dump(stats, f)
#
#    Step 3: In multi_tracker.py, add a GameDefinition for your game
#            (copy one of the existing ones and change the keys)
#
#  That's it! The tracker detects the file change and updates instantly.
# =============================================================================


# =============================================================================
#  COPY-PASTE SNIPPET  — add this inside your own Python game
# =============================================================================
SNIPPET = '''
# ── Put this at the top of your game file ─────────────────────────
import json
from pathlib import Path

STATS_FILE = Path(__file__).parent / "game_stats" / "my_game_stats.json"
STATS_FILE.parent.mkdir(exist_ok=True)

def save_stats(**kwargs):
    """Call this whenever any stat changes."""
    try:
        # Load existing to merge
        try:
            existing = json.loads(STATS_FILE.read_text())
        except Exception:
            existing = {}
        existing.update(kwargs)
        STATS_FILE.write_text(json.dumps(existing, indent=2))
    except Exception as e:
        print(f"Stats save failed: {e}")

# ── Example usage inside your game loop ───────────────────────────
# save_stats(score=100, level=3, enemies_killed=27, deaths=2)
'''


# =============================================================================
#  HILL CLIMB RACING  —  Demo Simulator
#  Slowly increases stats so you can see the tracker update live
# =============================================================================
def simulate_hill_climb(duration_sec: int = 120, quiet: bool = False):
    """Simulate a Hill Climb Racing session."""
    path = STATS_DIR / "hill_climb_stats.json"

    # Load existing or start fresh
    try:
        stats = json.loads(path.read_text())
    except Exception:
        stats = {
            "distance_m": 0, "coins_collected": 0, "flips": 0,
            "fuel_used": 0, "crashes": 0, "vehicles_unlocked": 1,
            "levels_completed": 0, "total_races": 0,
            "best_distance_m": 0, "play_time_min": 0
        }

    print(f"[Hill Climb] Simulating {duration_sec}s of gameplay...")
    print(f"             Stats file: {path}")
    print(f"             Open multi_tracker.py and watch Hill Climb Racing update live!\n")

    session_distance  = 0
    session_start     = time.time()
    race_in_progress  = True
    race_dist         = 0

    for tick in range(duration_sec):
        if not quiet:
            print(f"\r  ⏱ {tick+1:3d}s  |  dist: {stats['distance_m']:,}m  |  "
                  f"coins: {stats['coins_collected']:,}  |  "
                  f"races: {stats['total_races']}  |  "
                  f"flips: {stats['flips']}", end="", flush=True)

        # Simulate driving
        step = random.randint(30, 120)
        stats["distance_m"]     += step
        stats["fuel_used"]      += random.randint(1, 4)
        session_distance        += step
        race_dist               += step

        # Random flip
        if random.random() < 0.06:
            stats["flips"] += 1

        # Coin pickup
        stats["coins_collected"] += random.randint(0, 8)

        # End of race
        if race_dist > random.randint(800, 2500):
            stats["total_races"] += 1
            if race_dist > stats["best_distance_m"]:
                stats["best_distance_m"] = race_dist

            # Random crash
            if random.random() < 0.20:
                stats["crashes"] += 1

            race_dist = 0

        # Unlock new vehicle occasionally
        if stats["coins_collected"] > 1000 * (stats["vehicles_unlocked"] + 1):
            stats["vehicles_unlocked"] = min(stats["vehicles_unlocked"] + 1, 8)

        # Level completion
        if stats["total_races"] > 0 and stats["total_races"] % 3 == 0:
            new_lc = stats["total_races"] // 3
            if new_lc > stats["levels_completed"]:
                stats["levels_completed"] = new_lc

        stats["play_time_min"] = int((time.time() - session_start) / 60) + 1

        # Write file every tick — tracker will detect the change
        path.write_text(json.dumps(stats, indent=2))
        time.sleep(1)

    print(f"\n[Hill Climb] Simulation complete. Final stats:")
    for k, v in stats.items():
        print(f"  {k}: {v}")


# =============================================================================
#  AUTO DRIVE  —  Demo Simulator
# =============================================================================
def simulate_auto_drive(duration_sec: int = 120, quiet: bool = False):
    """Simulate an Auto Drive session."""
    path = STATS_DIR / "auto_drive_stats.json"

    try:
        stats = json.loads(path.read_text())
    except Exception:
        stats = {
            "km_driven": 0, "obstacles_avoided": 0, "crashes": 0,
            "max_speed_kmh": 0, "fuel_collected": 0, "levels_cleared": 0,
            "near_misses": 0, "total_races": 0, "play_time_min": 0
        }

    print(f"[Auto Drive] Simulating {duration_sec}s of gameplay...")
    session_start = time.time()

    for tick in range(duration_sec):
        if not quiet:
            print(f"\r  ⏱ {tick+1:3d}s  |  km: {stats['km_driven']}  |  "
                  f"avoided: {stats['obstacles_avoided']}  |  "
                  f"speed: {stats['max_speed_kmh']} km/h", end="", flush=True)

        # Driving step
        km_step = round(random.uniform(0.3, 1.8), 1)
        stats["km_driven"] = round(stats["km_driven"] + km_step, 1)

        # Obstacles
        avoided = random.randint(0, 3)
        stats["obstacles_avoided"] += avoided

        # Near miss
        if random.random() < 0.15:
            stats["near_misses"] += 1

        # Crash
        if random.random() < 0.03:
            stats["crashes"] += 1

        # Speed
        spd = random.randint(80, 220)
        if spd > stats["max_speed_kmh"]:
            stats["max_speed_kmh"] = spd

        # Fuel
        if random.random() < 0.08:
            stats["fuel_collected"] += 1

        # Race / level end
        if tick > 0 and tick % 20 == 0:
            stats["total_races"] += 1
        if tick > 0 and tick % 40 == 0:
            stats["levels_cleared"] += 1

        stats["play_time_min"] = int((time.time() - session_start) / 60) + 1
        path.write_text(json.dumps(stats, indent=2))
        time.sleep(1)

    print(f"\n[Auto Drive] Done. Final: {stats}")


# =============================================================================
#  DUNGEON QUEST  —  Demo Simulator
# =============================================================================
def simulate_dungeon(duration_sec: int = 120, quiet: bool = False):
    path = STATS_DIR / "dungeon_stats.json"
    try:
        stats = json.loads(path.read_text())
    except Exception:
        stats = {
            "enemies_killed": 0, "dungeons_cleared": 0, "gold_collected": 0,
            "items_looted": 0, "deaths": 0, "level_reached": 1,
            "spells_cast": 0, "bosses_defeated": 0, "play_time_min": 0
        }

    print(f"[Dungeon Quest] Simulating {duration_sec}s...")
    session_start = time.time()

    for tick in range(duration_sec):
        if not quiet:
            print(f"\r  ⏱ {tick+1:3d}s  |  kills: {stats['enemies_killed']}  |  "
                  f"gold: {stats['gold_collected']}  |  "
                  f"level: {stats['level_reached']}", end="", flush=True)

        stats["enemies_killed"] += random.randint(0, 4)
        stats["gold_collected"] += random.randint(0, 40)
        if random.random() < 0.12:
            stats["spells_cast"] += 1
        if random.random() < 0.05:
            stats["items_looted"] += 1
        if random.random() < 0.02:
            stats["deaths"] += 1
        if tick > 0 and tick % 30 == 0:
            stats["dungeons_cleared"] += 1
            if random.random() < 0.4:
                stats["bosses_defeated"] += 1
        if stats["enemies_killed"] > stats["level_reached"] * 25:
            stats["level_reached"] += 1

        stats["play_time_min"] = int((time.time() - session_start) / 60) + 1
        path.write_text(json.dumps(stats, indent=2))
        time.sleep(1)

    print(f"\n[Dungeon Quest] Done.")


# =============================================================================
#  ENTRY POINT
# =============================================================================
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Demo stat simulators for multi_tracker.py")
    parser.add_argument("--hill",     action="store_true", help="Simulate Hill Climb Racing")
    parser.add_argument("--auto",     action="store_true", help="Simulate Auto Drive")
    parser.add_argument("--dungeon",  action="store_true", help="Simulate Dungeon Quest")
    parser.add_argument("--all",      action="store_true", help="Simulate all games (in sequence)")
    parser.add_argument("--duration", type=int, default=120, help="Simulation duration in seconds (default: 120)")
    args = parser.parse_args()

    print("="*60)
    print("  Stat Simulators for Multi-Game Achievement Tracker")
    print("  Open multi_tracker.py alongside to see live updates!")
    print("="*60 + "\n")

    if args.all:
        print("Running all simulators for 60 seconds each...\n")
        simulate_hill_climb(60, quiet=False)
        simulate_auto_drive(60, quiet=False)
        simulate_dungeon(60, quiet=False)
    elif args.hill:
        simulate_hill_climb(args.duration)
    elif args.auto:
        simulate_auto_drive(args.duration)
    elif args.dungeon:
        simulate_dungeon(args.duration)
    else:
        print("Usage:")
        print("  python add_your_game.py --hill       (Hill Climb Racing)")
        print("  python add_your_game.py --auto       (Auto Drive)")
        print("  python add_your_game.py --dungeon    (Dungeon Quest)")
        print("  python add_your_game.py --all        (all games, 60s each)")
        print("  python add_your_game.py --hill --duration 300")
        print()
        print("COPY-PASTE SNIPPET to hook YOUR own game:")
        print(SNIPPET)
