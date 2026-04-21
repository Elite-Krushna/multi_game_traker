# =============================================================================
#  snake_game.py  —  Playable Snake Game
#  Writes stats to game_stats/snake_stats.json every time you eat food
#  or die — the multi_tracker.py reads that file automatically!
#
#  Controls:  Arrow keys or WASD
#  Quit:      Q  or close the window
# =============================================================================

import tkinter as tk
import json
import time
import random
from pathlib import Path

# ── Stats file location — same folder as multi_tracker.py reads ───────────
STATS_FILE = Path(__file__).parent / "game_stats" / "snake_stats.json"
STATS_FILE.parent.mkdir(exist_ok=True)

# ── Grid settings ─────────────────────────────────────────────────────────
CELL   = 22          # px per grid cell
COLS   = 25          # grid width
ROWS   = 20          # grid height
WIDTH  = COLS * CELL
HEIGHT = ROWS * CELL
FPS    = 9           # initial speed (frames / second)

# ── Colours ───────────────────────────────────────────────────────────────
BG       = "#1a1a2e"
SNAKE_H  = "#9b59b6"   # head colour
SNAKE_B  = "#7d3c98"   # body colour
FOOD_C   = "#e74c3c"   # food colour
TEXT_C   = "#ffffff"
DIM_C    = "#666666"
GRID_C   = "#16213e"


# =============================================================================
#  STATS TRACKER  —  persists across games (loads existing stats on start)
# =============================================================================
class StatsTracker:
    def __init__(self):
        self.data = self._load()
        self._session_start = time.time()

    def _load(self):
        try:
            with open(STATS_FILE, 'r') as f:
                return json.load(f)
        except Exception:
            return {
                "high_score":       0,
                "total_food_eaten": 0,
                "games_played":     0,
                "total_score":      0,
                "max_length":       0,
                "deaths":           0,
                "play_time_min":    0,
            }

    def save(self):
        """Write stats to disk — multi_tracker.py will detect the file change."""
        elapsed_min = int((time.time() - self._session_start) / 60)
        self.data["play_time_min"] = self.data.get("play_time_min", 0) + elapsed_min
        self._session_start = time.time()          # reset so we don't double-count

        try:
            with open(STATS_FILE, 'w') as f:
                json.dump(self.data, f, indent=2)
        except Exception as e:
            print(f"Stats save error: {e}")

    def on_food_eaten(self, score: int, length: int):
        self.data["total_food_eaten"] += 1
        self.data["total_score"]      += 1
        if score > self.data["high_score"]:
            self.data["high_score"] = score
        if length > self.data["max_length"]:
            self.data["max_length"] = length
        self.save()

    def on_game_over(self, score: int, length: int):
        self.data["games_played"] += 1
        self.data["deaths"]       += 1
        if score > self.data["high_score"]:
            self.data["high_score"] = score
        if length > self.data["max_length"]:
            self.data["max_length"] = length
        self.save()


# =============================================================================
#  SNAKE GAME
# =============================================================================
class SnakeGame:
    def __init__(self, root):
        self.root  = root
        self.stats = StatsTracker()
        self.root.title("🐍 Snake.py  —  Stats tracked by Achievement Tracker")
        self.root.configure(bg=BG)
        self.root.resizable(False, False)

        # ── Score display ────────────────────────────────────────────────
        info_fr = tk.Frame(root, bg="#0f0f1a", height=38)
        info_fr.pack(fill="x")
        info_fr.pack_propagate(False)

        self._score_lbl = tk.Label(info_fr, text="Score: 0", bg="#0f0f1a", fg=SNAKE_H,
                                   font=("Consolas", 12, "bold"))
        self._score_lbl.pack(side="left", padx=14)

        self._high_lbl  = tk.Label(info_fr, text=f"Best: {self.stats.data['high_score']}",
                                   bg="#0f0f1a", fg=DIM_C, font=("Consolas", 12))
        self._high_lbl.pack(side="left", padx=14)

        self._games_lbl = tk.Label(info_fr,
                                   text=f"Games: {self.stats.data['games_played']}",
                                   bg="#0f0f1a", fg=DIM_C, font=("Consolas", 11))
        self._games_lbl.pack(side="right", padx=14)

        # ── Canvas ───────────────────────────────────────────────────────
        self.canvas = tk.Canvas(root, width=WIDTH, height=HEIGHT,
                                bg=BG, highlightthickness=0)
        self.canvas.pack()

        # ── Subtle grid ──────────────────────────────────────────────────
        for x in range(0, WIDTH, CELL):
            self.canvas.create_line(x, 0, x, HEIGHT, fill=GRID_C, width=1)
        for y in range(0, HEIGHT, CELL):
            self.canvas.create_line(0, y, WIDTH, y, fill=GRID_C, width=1)

        # ── Key bindings ─────────────────────────────────────────────────
        root.bind("<Up>",    lambda e: self._set_dir(0, -1))
        root.bind("<Down>",  lambda e: self._set_dir(0,  1))
        root.bind("<Left>",  lambda e: self._set_dir(-1, 0))
        root.bind("<Right>", lambda e: self._set_dir( 1, 0))
        root.bind("<w>",     lambda e: self._set_dir(0, -1))
        root.bind("<s>",     lambda e: self._set_dir(0,  1))
        root.bind("<a>",     lambda e: self._set_dir(-1, 0))
        root.bind("<d>",     lambda e: self._set_dir( 1, 0))
        root.bind("<q>",     lambda e: root.destroy())
        root.bind("<r>",     lambda e: self._new_game())

        self._new_game()

    # ── Game state reset ─────────────────────────────────────────────────
    def _new_game(self):
        self._snake  = [(COLS//2, ROWS//2),
                        (COLS//2 - 1, ROWS//2),
                        (COLS//2 - 2, ROWS//2)]
        self._dir    = (1, 0)           # moving right
        self._next   = (1, 0)           # buffered direction
        self._score  = 0
        self._alive  = True
        self._speed  = FPS
        self._food   = self._random_food()
        self._after_id = None

        self._score_lbl.config(text="Score: 0")
        self._tick()

    # ── Direction (prevent reversing) ────────────────────────────────────
    def _set_dir(self, dx, dy):
        # Cannot reverse directly
        if (dx, dy) != (-self._dir[0], -self._dir[1]):
            self._next = (dx, dy)

    def _random_food(self):
        while True:
            pos = (random.randint(0, COLS-1), random.randint(0, ROWS-1))
            if pos not in self._snake:
                return pos

    # ── Game tick ────────────────────────────────────────────────────────
    def _tick(self):
        if not self._alive:
            return

        self._dir   = self._next
        head        = self._snake[0]
        new_head    = (head[0] + self._dir[0], head[1] + self._dir[1])

        # ── Wall collision ────────────────────────────────────────────────
        if not (0 <= new_head[0] < COLS and 0 <= new_head[1] < ROWS):
            self._game_over()
            return

        # ── Self collision ────────────────────────────────────────────────
        if new_head in self._snake:
            self._game_over()
            return

        self._snake.insert(0, new_head)

        # ── Food ──────────────────────────────────────────────────────────
        if new_head == self._food:
            self._score += 1
            self._food   = self._random_food()
            self.stats.on_food_eaten(self._score, len(self._snake))
            self._score_lbl.config(text=f"Score: {self._score}")
            self._high_lbl.config(
                text=f"Best: {self.stats.data['high_score']}")
            # Speed up every 5 food
            if self._score % 5 == 0:
                self._speed = min(FPS + self._score // 2, 25)
        else:
            self._snake.pop()

        self._draw()
        delay = max(40, 1000 // self._speed)
        self._after_id = self.root.after(delay, self._tick)

    # ── Draw frame ────────────────────────────────────────────────────────
    def _draw(self):
        self.canvas.delete("dynamic")       # clear only game objects

        # Food — pulsing red square
        fx, fy = self._food
        self.canvas.create_rectangle(
            fx*CELL+3, fy*CELL+3, (fx+1)*CELL-3, (fy+1)*CELL-3,
            fill=FOOD_C, outline="#ff6b6b", width=2, tags="dynamic")

        # Snake body
        for i, (x, y) in enumerate(self._snake):
            color = SNAKE_H if i == 0 else SNAKE_B
            margin = 1 if i > 0 else 0
            self.canvas.create_rectangle(
                x*CELL + margin, y*CELL + margin,
                (x+1)*CELL - margin, (y+1)*CELL - margin,
                fill=color, outline="#0d0d1a" if i > 0 else SNAKE_H,
                width=1, tags="dynamic")

        # Eyes on head
        hx, hy = self._snake[0]
        dx, dy = self._dir
        # Simple eyes
        if dx == 1:   ex1, ey1, ex2, ey2 = 14, 4, 14, 14
        elif dx == -1:ex1, ey1, ex2, ey2 = 6,  4, 6,  14
        elif dy == -1:ex1, ey1, ex2, ey2 = 5,  6, 15, 6
        else:         ex1, ey1, ex2, ey2 = 5, 14, 15, 14

        bx, by = hx*CELL, hy*CELL
        self.canvas.create_oval(bx+ex1-2, by+ey1-2, bx+ex1+2, by+ey1+2,
                                fill="white", tags="dynamic")
        self.canvas.create_oval(bx+ex2-2, by+ey2-2, bx+ex2+2, by+ey2+2,
                                fill="white", tags="dynamic")

    # ── Game Over ─────────────────────────────────────────────────────────
    def _game_over(self):
        self._alive = False
        if self._after_id:
            self.root.after_cancel(self._after_id)

        self.stats.on_game_over(self._score, len(self._snake))
        self._games_lbl.config(text=f"Games: {self.stats.data['games_played']}")

        # Flash red then show overlay
        self._flash(3, lambda: self._show_game_over_overlay())

    def _flash(self, count, callback):
        """Flash the snake red."""
        if count <= 0:
            callback()
            return
        color = FOOD_C if count % 2 == 1 else SNAKE_B
        self.canvas.delete("dynamic")
        for x, y in self._snake:
            self.canvas.create_rectangle(
                x*CELL, y*CELL, (x+1)*CELL, (y+1)*CELL,
                fill=color, outline="", tags="dynamic")
        self.root.after(120, self._flash, count-1, callback)

    def _show_game_over_overlay(self):
        cx, cy = WIDTH // 2, HEIGHT // 2

        # Dark overlay
        self.canvas.create_rectangle(0, 0, WIDTH, HEIGHT,
                                     fill="#000000", stipple="gray50",
                                     tags="dynamic")
        self.canvas.create_text(cx, cy - 40, text="GAME OVER",
                                fill="#e74c3c", font=("Consolas", 28, "bold"),
                                tags="dynamic")
        self.canvas.create_text(cx, cy,
                                text=f"Score: {self._score}",
                                fill=TEXT_C, font=("Consolas", 16),
                                tags="dynamic")
        self.canvas.create_text(cx, cy + 30,
                                text=f"Best: {self.stats.data['high_score']}",
                                fill=SNAKE_H, font=("Consolas", 14),
                                tags="dynamic")
        self.canvas.create_text(cx, cy + 70,
                                text="Press  R  to restart  |  Q  to quit",
                                fill=DIM_C, font=("Consolas", 11),
                                tags="dynamic")
        self.canvas.create_text(cx, HEIGHT - 18,
                                text="📊 Stats auto-saved → Achievement Tracker will update!",
                                fill="#5bc0de", font=("Consolas", 9),
                                tags="dynamic")


# =============================================================================
#  MAIN
# =============================================================================
if __name__ == "__main__":
    root = tk.Tk()
    game = SnakeGame(root)
    root.mainloop()
