# main.py (single file) Python 3 + Pygame
#
# Requested changes:
# - Compact HUD (HP/XP/LV/SCORE) on TOP-LEFT, smaller + cleaner, always visible.
# - Detailed stats panel toggled with T (pretty + neat).
# - Score system + local leaderboard (top 10) stored in leaderboard.json
#   - Score increases from: kills + XP pickups + survival time.
#   - On Game Over: type your name, press ENTER to submit.
#
# Controls:
# - WASD move | SPACE dash (kills) | Mouse LMB fire (if Auto-Fire OFF)
# - Q bomb | V vacuum | TAB upgrades | 1-4 switch weapons
# - E toggle Auto-Fire | R toggle Auto-Aim | T toggle Stats panel
# - P pause | ALT+ENTER fullscreen | ESC quit | (Game Over) R restart
#
# No external assets / no extra libs.

from __future__ import annotations

import math
import random
import sys
import json
import os
from dataclasses import dataclass
from array import array

import pygame

# -----------------------------
# UI SCALE
# -----------------------------
UI_SCALE = 1.20

# -----------------------------
# SETTINGS
# -----------------------------
FPS = 60
WORLD_W, WORLD_H = 3600, 2600

PLAYER_RADIUS = 16
PLAYER_MAX_HP = 100
PLAYER_SPEED = 270.0

DASH_SPEED = 780.0
DASH_DURATION = 0.15
DASH_COOLDOWN = 0.95
DASH_DAMAGE = 38
DASH_HIT_COOLDOWN = 0.22

BOMB_RADIUS = 160
BOMB_DAMAGE = 75
BOMB_COOLDOWN = 5.5

VACUUM_DURATION = 2.5
VACUUM_COOLDOWN = 10.0
VACUUM_PULL_SPEED = 820.0

ENEMY_RADIUS = 14
ENEMY_SPEED_BASE = 105.0
ENEMY_HP_BASE = 30

SPAWN_INTERVAL_START = 1.35
SPAWN_INTERVAL_MIN = 0.35
DIFFICULTY_RAMP = 0.010
ENEMY_CAP_BASE = 26
ENEMY_CAP_RAMP = 0.15

# shooter enemy bullets
E_BULLET_R = 4
E_BULLET_SPEED = 240.0
E_BULLET_DMG = 16
E_SHOOT_CD = 2.2

SHOT_RADIUS = 4

XP_PICKUP_RADIUS = 34
LEVEL_XP_BASE = 40
LEVEL_XP_GROWTH = 1.25

HIT_I_FRAMES = 0.35
ENEMY_CONTACT_DPS = 18.0

FONT_SIZE = int(18 * UI_SCALE)

# Guardar en el HOME del usuario para que también funcione cuando se ejecuta
# como bundle de PyInstaller (donde el directorio actual puede ser read-only).
LEADERBOARD_PATH = os.path.join(
    os.path.expanduser("~"), ".prototype_tank_game_leaderboard.json"
)
LEADERBOARD_MAX = 10

# -----------------------------
# Colors
# -----------------------------
C_BG_1 = (14, 15, 18)
C_BG_2 = (20, 22, 30)
C_GRID = (26, 28, 38)
C_OBS_FILL = (52, 56, 68)
C_OBS_EDGE = (92, 98, 120)

C_PLAYER = (90, 140, 240)
C_PLAYER_HIT = (140, 170, 255)

C_ENEMY = (220, 90, 90)
C_ENEMY_FAST = (240, 170, 90)
C_ENEMY_TANK = (170, 110, 240)
C_ENEMY_SHOOT = (90, 230, 230)
C_ENEMY_ELITE = (255, 230, 120)

C_BULLET = (245, 245, 245)
C_BULLET_GLOW = (210, 230, 255)

C_EBULLET = (255, 160, 160)

C_XP = (90, 220, 120)
C_XP_BIG = (120, 255, 170)
C_TEXT = (240, 240, 245)

C_LASER = (255, 60, 60)
C_LASER_GLOW = (255, 120, 120)

C_PANEL_BG = (0, 0, 0, 130)
C_PANEL_EDGE = (120, 130, 160)

RESOLUTIONS_FALLBACK = [(1280, 720), (1600, 900), (1920, 1080), (2560, 1440)]


# -----------------------------
# UTILS
# -----------------------------
def clamp(x, a, b):
    return max(a, min(b, x))


def vec_len(x, y):
    return math.hypot(x, y)


def vec_norm(x, y):
    l = vec_len(x, y)
    if l == 0:
        return 0.0, 0.0
    return x / l, y / l


def circle_collide(ax, ay, ar, bx, by, br):
    dx, dy = bx - ax, by - ay
    return (dx * dx + dy * dy) <= (ar + br) ** 2


def clamp_world(x, y, r):
    return clamp(x, r, WORLD_W - r), clamp(y, r, WORLD_H - r)


def resolve_circle_vs_rect(cx, cy, r, rect: pygame.Rect):
    closest_x = clamp(cx, rect.left, rect.right)
    closest_y = clamp(cy, rect.top, rect.bottom)
    dx = cx - closest_x
    dy = cy - closest_y
    dist2 = dx * dx + dy * dy
    if dist2 >= r * r:
        return cx, cy
    dist = math.sqrt(dist2) if dist2 > 0 else 0.0
    if dist == 0.0:
        left_pen = abs(cx - rect.left)
        right_pen = abs(rect.right - cx)
        top_pen = abs(cy - rect.top)
        bot_pen = abs(rect.bottom - cy)
        m = min(left_pen, right_pen, top_pen, bot_pen)
        if m == left_pen:
            cx = rect.left - r
        elif m == right_pen:
            cx = rect.right + r
        elif m == top_pen:
            cy = rect.top - r
        else:
            cy = rect.bottom + r
        return cx, cy
    nx, ny = dx / dist, dy / dist
    push = r - dist
    return cx + nx * push, cy + ny * push


def point_in_any_rect(x, y, rects: list[pygame.Rect]) -> bool:
    for r in rects:
        if r.collidepoint(x, y):
            return True
    return False


def spawn_outside_camera(cam_rect, margin=240):
    ex = pygame.Rect(cam_rect)
    ex.inflate_ip(margin * 2, margin * 2)
    side = random.randint(0, 3)
    if side == 0:
        x = random.uniform(ex.left, ex.right)
        y = ex.top - margin
    elif side == 1:
        x = ex.right + margin
        y = random.uniform(ex.top, ex.bottom)
    elif side == 2:
        x = random.uniform(ex.left, ex.right)
        y = ex.bottom + margin
    else:
        x = ex.left - margin
        y = random.uniform(ex.top, ex.bottom)
    x = clamp(x, 0, WORLD_W)
    y = clamp(y, 0, WORLD_H)
    return x, y


def raycast_obstacles(px, py, dx, dy, max_dist, obstacles, step=10.0):
    dist = 0.0
    x, y = px, py
    while dist < max_dist:
        x += dx * step
        y += dy * step
        dist += step
        if x < 0 or x > WORLD_W or y < 0 or y > WORLD_H:
            break
        if point_in_any_rect(x, y, obstacles):
            return x, y
    return x, y


def dist_point_to_segment(px, py, ax, ay, bx, by):
    abx, aby = bx - ax, by - ay
    apx, apy = px - ax, py - ay
    ab2 = abx * abx + aby * aby
    if ab2 <= 1e-9:
        return math.hypot(px - ax, py - ay)
    t = (apx * abx + apy * aby) / ab2
    t = clamp(t, 0.0, 1.0)
    cx = ax + abx * t
    cy = ay + aby * t
    return math.hypot(px - cx, py - cy)


def draw_panel(screen, rect: pygame.Rect, radius=14, edge_w=2):
    surf = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
    pygame.draw.rect(surf, C_PANEL_BG, (0, 0, rect.w, rect.h), border_radius=radius)
    pygame.draw.rect(surf, (*C_PANEL_EDGE, 220), (0, 0, rect.w, rect.h), edge_w, border_radius=radius)
    screen.blit(surf, rect.topleft)


def draw_bar(screen, x, y, w, h, ratio, fill_color, back=(30, 32, 40), edge=(80, 84, 100)):
    ratio = clamp(ratio, 0.0, 1.0)
    pygame.draw.rect(screen, back, (x, y, w, h), border_radius=h // 2)
    pygame.draw.rect(screen, edge, (x, y, w, h), 2, border_radius=h // 2)
    fw = int(w * ratio)
    if fw > 0:
        pygame.draw.rect(screen, fill_color, (x, y, fw, h), border_radius=h // 2)


# -----------------------------
# AUDIO (no files)
# -----------------------------
def make_tone(freq=440, duration=0.08, volume=0.25, sample_rate=44100, wave="sine"):
    n = int(sample_rate * duration)
    buf = array("h")
    amp = int(32767 * clamp(volume, 0.0, 1.0))
    for i in range(n):
        t = i / sample_rate
        if wave == "square":
            s = 1.0 if math.sin(2 * math.pi * freq * t) >= 0 else -1.0
        elif wave == "tri":
            s = 2 / math.pi * math.asin(math.sin(2 * math.pi * freq * t))
        else:
            s = math.sin(2 * math.pi * freq * t)
        decay = 1.0 - (i / n)
        v = int(amp * s * (0.35 + 0.65 * decay))
        buf.append(v)
    return pygame.mixer.Sound(buffer=buf.tobytes())


def make_music_loop(sample_rate=44100, seconds=12.0, volume=0.10):
    n = int(sample_rate * seconds)
    buf = array("h")
    amp = int(32767 * clamp(volume, 0.0, 1.0))
    scale = [0, 3, 5, 7, 10]
    root = 110.0
    bpm = 120
    spb = 60.0 / bpm

    def hz(semitones):
        return root * (2 ** (semitones / 12.0))

    for i in range(n):
        t = i / sample_rate
        beat = int(t / spb)
        note = scale[beat % len(scale)] + (12 if (beat // len(scale)) % 2 else 0)
        f1 = hz(note)
        bass_note = (0 if (beat // 4) % 2 == 0 else 5)
        f2 = hz(bass_note - 12)

        s1 = math.sin(2 * math.pi * f1 * t)
        s2 = math.sin(2 * math.pi * f2 * t)
        phase = (t % spb) / spb
        gate = 0.25 + 0.75 * (1.0 - phase) ** 2
        s = (0.55 * s1 + 0.45 * s2) * gate
        s = math.tanh(s * 1.35)
        buf.append(int(amp * s))

    return pygame.mixer.Sound(buffer=buf.tobytes())


# -----------------------------
# SPRITES
# -----------------------------
def _gloss_rect(surf, rect, c1, c2, radius=6):
    pygame.draw.rect(surf, c1, rect, border_radius=radius)
    pygame.draw.rect(surf, c2, rect, 2, border_radius=radius)
    hi = pygame.Rect(rect.x + 2, rect.y + 2, rect.w - 4, rect.h // 2)
    pygame.draw.rect(surf, (255, 255, 255, 60), hi, border_radius=radius)


def make_weapon_sprite(kind: str):
    w, h = 54, 22
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    if kind == "pistol":
        _gloss_rect(s, pygame.Rect(6, 7, 26, 8), (210, 210, 220), (150, 150, 170), 4)
        _gloss_rect(s, pygame.Rect(30, 8, 16, 6), (235, 235, 240), (160, 160, 180), 4)
        _gloss_rect(s, pygame.Rect(16, 12, 8, 10), (90, 90, 110), (40, 40, 55), 3)
        pygame.draw.circle(s, (255, 200, 80), (44, 11), 2)
    elif kind == "smg":
        _gloss_rect(s, pygame.Rect(6, 7, 32, 8), (185, 230, 205), (90, 140, 120), 4)
        _gloss_rect(s, pygame.Rect(36, 8, 14, 6), (220, 245, 230), (110, 160, 140), 4)
        _gloss_rect(s, pygame.Rect(18, 13, 8, 9), (60, 75, 70), (20, 30, 28), 3)
        _gloss_rect(s, pygame.Rect(26, 13, 7, 9), (120, 150, 140), (60, 90, 80), 3)
        pygame.draw.circle(s, (120, 255, 200), (10, 11), 2)
    elif kind == "shotgun":
        _gloss_rect(s, pygame.Rect(6, 9, 38, 6), (235, 220, 200), (150, 130, 110), 4)
        _gloss_rect(s, pygame.Rect(18, 14, 14, 8), (190, 150, 90), (110, 80, 45), 4)
        pygame.draw.rect(s, (255, 220, 120), (44, 10, 4, 4), border_radius=2)
        pygame.draw.circle(s, (255, 210, 120), (48, 12), 3, 1)
    elif kind == "sniper":
        _gloss_rect(s, pygame.Rect(6, 9, 42, 6), (210, 210, 220), (140, 140, 160), 4)
        _gloss_rect(s, pygame.Rect(20, 4, 16, 6), (90, 95, 115), (40, 45, 60), 4)
        _gloss_rect(s, pygame.Rect(16, 14, 10, 8), (70, 70, 90), (30, 30, 45), 3)
        pygame.draw.circle(s, (255, 60, 60), (50, 12), 3)
        pygame.draw.circle(s, (255, 140, 140), (50, 12), 6, 1)
    return s


def make_chest_sprite():
    s = pygame.Surface((26, 20), pygame.SRCALPHA)
    _gloss_rect(s, pygame.Rect(2, 8, 22, 10), (170, 120, 60), (120, 80, 40), 5)
    _gloss_rect(s, pygame.Rect(2, 2, 22, 8), (200, 160, 90), (120, 80, 40), 5)
    pygame.draw.rect(s, (240, 210, 110), (11, 10, 4, 5), border_radius=2)
    pygame.draw.circle(s, (255, 245, 200), (13, 12), 8, 1)
    return s


# -----------------------------
# Leaderboard
# -----------------------------
class Leaderboard:
    def __init__(self, path=LEADERBOARD_PATH, limit=LEADERBOARD_MAX):
        self.path = path
        self.limit = limit
        self.entries = self._load()

    def _load(self):
        if not os.path.exists(self.path):
            return []
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                out = []
                for e in data:
                    if isinstance(e, dict) and "name" in e and "score" in e:
                        out.append({"name": str(e["name"])[:16], "score": int(e["score"])})
                out.sort(key=lambda x: x["score"], reverse=True)
                return out[: self.limit]
        except Exception:
            pass
        return []

    def _save(self):
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.entries[: self.limit], f, indent=2)
        except Exception:
            pass

    def submit(self, name: str, score: int):
        name = (name.strip() or "PLAYER")[:16]
        self.entries.append({"name": name, "score": int(score)})
        self.entries.sort(key=lambda x: x["score"], reverse=True)
        self.entries = self.entries[: self.limit]
        self._save()

    def rank_of(self, score: int) -> int | None:
        tmp = sorted(self.entries + [{"name": "_", "score": int(score)}], key=lambda x: x["score"], reverse=True)
        for i, e in enumerate(tmp, start=1):
            if e["name"] == "_" and e["score"] == int(score):
                return i
        return None


# -----------------------------
# ENTITIES
# -----------------------------
@dataclass
class Bullet:
    x: float
    y: float
    vx: float
    vy: float
    dmg: int
    r: int = SHOT_RADIUS
    alive: bool = True
    tx: float = 0.0
    ty: float = 0.0

    def update(self, dt: float, obstacles: list[pygame.Rect]):
        self.tx, self.ty = self.x, self.y
        step_dist = vec_len(self.vx * dt, self.vy * dt)
        steps = max(1, int(step_dist / 10.0))
        sdt = dt / steps
        for _ in range(steps):
            if not self.alive:
                break
            self.x += self.vx * sdt
            self.y += self.vy * sdt
            if point_in_any_rect(self.x, self.y, obstacles):
                self.alive = False
                break
            if self.x < -240 or self.x > WORLD_W + 240 or self.y < -240 or self.y > WORLD_H + 240:
                self.alive = False
                break

    def draw(self, screen, camx, camy):
        x0, y0 = int(self.tx - camx), int(self.ty - camy)
        x1, y1 = int(self.x - camx), int(self.y - camy)
        pygame.draw.line(screen, (210, 210, 210), (x0, y0), (x1, y1), 2)
        pygame.draw.circle(screen, C_BULLET_GLOW, (x1, y1), self.r + 3, 1)
        pygame.draw.circle(screen, C_BULLET, (x1, y1), self.r)


@dataclass
class EnemyBullet:
    x: float
    y: float
    vx: float
    vy: float
    dmg: int
    r: int = E_BULLET_R
    alive: bool = True

    def update(self, dt, obstacles):
        self.x += self.vx * dt
        self.y += self.vy * dt
        if point_in_any_rect(self.x, self.y, obstacles):
            self.alive = False
        if self.x < -240 or self.x > WORLD_W + 240 or self.y < -240 or self.y > WORLD_H + 240:
            self.alive = False

    def draw(self, screen, camx, camy):
        sx, sy = int(self.x - camx), int(self.y - camy)
        pygame.draw.circle(screen, (255, 80, 80), (sx, sy), self.r + 3, 1)
        pygame.draw.circle(screen, C_EBULLET, (sx, sy), self.r)


@dataclass
class XPOrb:
    x: float
    y: float
    value: int
    r: int
    alive: bool = True

    def draw(self, screen, camx, camy):
        sx, sy = int(self.x - camx), int(self.y - camy)
        col = C_XP_BIG if self.value >= 25 else C_XP
        pygame.draw.circle(screen, (20, 60, 35), (sx, sy), self.r + 6)
        pygame.draw.circle(screen, col, (sx, sy), self.r)
        pygame.draw.circle(screen, (220, 255, 235), (sx, sy), self.r + 2, 1)


@dataclass
class Chest:
    x: float
    y: float
    r: int = 18
    alive: bool = True

    def draw(self, screen, camx, camy, sprite):
        sx, sy = int(self.x - camx), int(self.y - camy)
        shadow = pygame.Rect(sx - 14 + 4, sy - 10 + 8, 28, 18)
        pygame.draw.ellipse(screen, (0, 0, 0), shadow)
        rect = sprite.get_rect(center=(sx, sy))
        screen.blit(sprite, rect)


@dataclass
class BombWave:
    x: float
    y: float
    t: float = 0.0
    alive: bool = True

    def update(self, dt):
        self.t += dt
        if self.t > 0.35:
            self.alive = False

    def draw(self, screen, camx, camy):
        sx, sy = int(self.x - camx), int(self.y - camy)
        r = int(BOMB_RADIUS * (0.25 + 0.75 * (self.t / 0.35)))
        a = int(180 * (1.0 - self.t / 0.35))
        surf = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
        pygame.draw.circle(surf, (255, 200, 90, a), (r + 2, r + 2), r, 4)
        screen.blit(surf, (sx - r - 2, sy - r - 2))


@dataclass
class Enemy:
    x: float
    y: float
    hp: float
    speed: float
    kind: str  # normal/runner/tank/shooter
    elite: bool = False
    r: int = ENEMY_RADIUS
    alive: bool = True
    shoot_t: float = 0.0

    def color(self):
        if self.elite:
            return C_ENEMY_ELITE
        if self.kind == "runner":
            return C_ENEMY_FAST
        if self.kind == "tank":
            return C_ENEMY_TANK
        if self.kind == "shooter":
            return C_ENEMY_SHOOT
        return C_ENEMY

    def update(self, dt: float, px: float, py: float, obstacles: list[pygame.Rect]):
        dx, dy = px - self.x, py - self.y
        nx, ny = vec_norm(dx, dy)

        if self.kind == "shooter":
            d = vec_len(dx, dy)
            if d < 260:
                nx, ny = -nx, -ny
            elif d < 420:
                nx, ny = 0.0, 0.0

        self.x += nx * self.speed * dt
        for ob in obstacles:
            self.x, self.y = resolve_circle_vs_rect(self.x, self.y, self.r, ob)

        self.y += ny * self.speed * dt
        for ob in obstacles:
            self.x, self.y = resolve_circle_vs_rect(self.x, self.y, self.r, ob)

        self.x, self.y = clamp_world(self.x, self.y, self.r)

    def take_damage(self, dmg: float):
        self.hp -= dmg
        if self.hp <= 0:
            self.alive = False

    def draw(self, screen, camx, camy):
        sx, sy = int(self.x - camx), int(self.y - camy)
        pygame.draw.circle(screen, (0, 0, 0), (sx + 4, sy + 6), self.r + 3)
        pygame.draw.circle(screen, (70, 30, 30), (sx, sy), self.r + 4)
        pygame.draw.circle(screen, self.color(), (sx, sy), self.r)
        if self.elite:
            pygame.draw.circle(screen, (255, 240, 200), (sx, sy), self.r + 6, 1)


# -----------------------------
# WEAPONS
# -----------------------------
class Weapon:
    name = "Weapon"

    def __init__(self, sprite: pygame.Surface, cooldown: float, bullet_speed: float, damage: int):
        self.sprite = sprite
        self.cooldown = cooldown
        self.timer = 0.0
        self.bullet_speed = bullet_speed
        self.damage = damage

    def update(self, dt: float):
        self.timer = max(0.0, self.timer - dt)

    def can_fire(self) -> bool:
        return self.timer <= 0.0

    def reset(self):
        self.timer = self.cooldown

    def draw(self, screen, camx, camy, px, py, aim_angle_rad: float):
        angle_deg = -math.degrees(aim_angle_rad)
        spr = pygame.transform.rotate(self.sprite, angle_deg)
        sx, sy = int(px - camx), int(py - camy)
        ox = math.cos(aim_angle_rad) * (PLAYER_RADIUS + 8)
        oy = math.sin(aim_angle_rad) * (PLAYER_RADIUS + 8)
        rect = spr.get_rect(center=(sx + int(ox), sy + int(oy)))
        screen.blit(spr, rect)

    def fire(self, game, origin_x, origin_y, dir_x, dir_y):
        raise NotImplementedError


class Pistol(Weapon):
    name = "Pistol"

    def __init__(self, sprite):
        super().__init__(sprite, cooldown=0.20, bullet_speed=820.0, damage=18)

    def fire(self, game, ox, oy, dx, dy):
        bx = ox + dx * (PLAYER_RADIUS + 10)
        by = oy + dy * (PLAYER_RADIUS + 10)
        game.spawn_bullet(bx, by, dx * self.bullet_speed, dy * self.bullet_speed, self.damage)
        self.reset()
        game.sfx_shoot.play()
        game.shake(0.6)


class SMG(Weapon):
    name = "SMG"

    def __init__(self, sprite):
        super().__init__(sprite, cooldown=0.08, bullet_speed=920.0, damage=8)
        self.spread = 0.08

    def fire(self, game, ox, oy, dx, dy):
        a = math.atan2(dy, dx) + random.uniform(-self.spread, self.spread)
        dx2, dy2 = math.cos(a), math.sin(a)
        bx = ox + dx2 * (PLAYER_RADIUS + 10)
        by = oy + dy2 * (PLAYER_RADIUS + 10)
        game.spawn_bullet(bx, by, dx2 * self.bullet_speed, dy2 * self.bullet_speed, self.damage)
        self.reset()
        game.sfx_shoot.play()
        game.shake(0.35)


class Shotgun(Weapon):
    name = "Shotgun"

    def __init__(self, sprite):
        super().__init__(sprite, cooldown=0.62, bullet_speed=700.0, damage=12)
        self.pellets = 6
        self.spread = 0.30

    def fire(self, game, ox, oy, dx, dy):
        base = math.atan2(dy, dx)
        for _ in range(self.pellets):
            a = base + random.uniform(-self.spread, self.spread)
            dx2, dy2 = math.cos(a), math.sin(a)
            bx = ox + dx2 * (PLAYER_RADIUS + 10)
            by = oy + dy2 * (PLAYER_RADIUS + 10)
            game.spawn_bullet(bx, by, dx2 * self.bullet_speed, dy2 * self.bullet_speed, self.damage)
        self.reset()
        game.sfx_shoot.play()
        game.shake(1.1)


class Sniper(Weapon):
    name = "Sniper"

    def __init__(self, sprite):
        super().__init__(sprite, cooldown=1.05, bullet_speed=0.0, damage=10_000)  # hitscan
        self.laser_flash = 0.0

    def update(self, dt: float):
        super().update(dt)
        self.laser_flash = max(0.0, self.laser_flash - dt)

    def draw_preview(self, screen, camx, camy, px, py, aim_angle_rad: float, obstacles: list[pygame.Rect]):
        mx = px + math.cos(aim_angle_rad) * (PLAYER_RADIUS + 14)
        my = py + math.sin(aim_angle_rad) * (PLAYER_RADIUS + 14)
        dx, dy = math.cos(aim_angle_rad), math.sin(aim_angle_rad)
        hx, hy = raycast_obstacles(mx, my, dx, dy, 2600.0, obstacles, step=10.0)
        x0, y0 = int(mx - camx), int(my - camy)
        x1, y1 = int(hx - camx), int(hy - camy)

        pygame.draw.line(screen, C_LASER_GLOW, (x0, y0), (x1, y1), 4)
        pygame.draw.line(screen, C_LASER, (x0, y0), (x1, y1), 2)
        if self.laser_flash > 0:
            pygame.draw.line(screen, (255, 190, 190), (x0, y0), (x1, y1), 10)

    def fire(self, game, ox, oy, dx, dy):
        sx = ox + dx * (PLAYER_RADIUS + 14)
        sy = oy + dy * (PLAYER_RADIUS + 14)
        ex, ey = raycast_obstacles(sx, sy, dx, dy, 2600.0, game.obstacles, step=10.0)

        thickness = 10.0
        hit_any = False
        hit_count = 0
        for e in game.enemies:
            if not e.alive:
                continue
            d = dist_point_to_segment(e.x, e.y, sx, sy, ex, ey)
            if d <= (e.r + thickness * 0.5):
                e.take_damage(self.damage)
                hit_any = True
                hit_count += 1

        # score: bonus for multi-penetration
        if hit_count > 0:
            game.score += 30 * hit_count

        game.sniper_beams.append({"sx": sx, "sy": sy, "ex": ex, "ey": ey, "t": 0.10})
        self.reset()
        self.laser_flash = 0.09
        game.sfx_sniper.play()
        game.shake(1.9 if hit_any else 1.2)


# -----------------------------
# PLAYER
# -----------------------------
class Player:
    def __init__(self, sprites: dict):
        self.x = WORLD_W / 2
        self.y = WORLD_H / 2
        self.r = PLAYER_RADIUS

        self.max_hp = PLAYER_MAX_HP
        self.hp = float(self.max_hp)
        self.speed = PLAYER_SPEED

        self.xp_magnet = 1.0
        self.crit_chance = 0.08
        self.crit_mult = 2.0

        self.dash_cooldown = DASH_COOLDOWN
        self.bomb_cd = BOMB_COOLDOWN
        self.vacuum_cd = VACUUM_COOLDOWN

        self.bomb_timer = 0.0
        self.vacuum_timer = 0.0
        self.vacuum_active_t = 0.0

        self.weapons: list[Weapon] = []
        self.unlocked: set[str] = set()
        self.add_weapon(Pistol(sprites["pistol"]))
        self.active_weapon = 0

        self.dash_timer = 0.0
        self.dash_cooldown_timer = 0.0
        self.dash_dir = (0.0, 0.0)
        self.dash_hit_timers = {}

        self.xp = 0
        self.level = 1
        self.xp_to_next = self._xp_needed(self.level)
        self.upgrade_points = 0

        self.iframes = 0.0

        self.auto_fire = False
        self.auto_aim = False

    def _xp_needed(self, level: int) -> int:
        return int(LEVEL_XP_BASE * (LEVEL_XP_GROWTH ** (level - 1)))

    def add_weapon(self, w: Weapon):
        if w.name in self.unlocked:
            return
        self.unlocked.add(w.name)
        self.weapons.append(w)

    def set_active_by_index(self, idx: int):
        if 0 <= idx < len(self.weapons):
            self.active_weapon = idx

    def active(self) -> Weapon:
        return self.weapons[self.active_weapon]

    def update_timers(self, dt: float):
        self.iframes = max(0.0, self.iframes - dt)
        self.dash_timer = max(0.0, self.dash_timer - dt)
        self.dash_cooldown_timer = max(0.0, self.dash_cooldown_timer - dt)
        self.bomb_timer = max(0.0, self.bomb_timer - dt)
        self.vacuum_timer = max(0.0, self.vacuum_timer - dt)
        self.vacuum_active_t = max(0.0, self.vacuum_active_t - dt)

        for w in self.weapons:
            w.update(dt)

        dead = []
        for k in self.dash_hit_timers:
            self.dash_hit_timers[k] -= dt
            if self.dash_hit_timers[k] <= 0:
                dead.append(k)
        for k in dead:
            del self.dash_hit_timers[k]

    def start_dash(self, move_dir):
        if self.dash_cooldown_timer > 0 or self.dash_timer > 0:
            return False
        mx, my = move_dir
        if mx == 0 and my == 0:
            return False
        nx, ny = vec_norm(mx, my)
        self.dash_dir = (nx, ny)
        self.dash_timer = DASH_DURATION
        self.dash_cooldown_timer = self.dash_cooldown
        self.iframes = max(self.iframes, DASH_DURATION)
        return True

    def is_dashing(self) -> bool:
        return self.dash_timer > 0

    def trigger_bomb(self):
        if self.bomb_timer <= 0.0:
            self.bomb_timer = self.bomb_cd
            return True
        return False

    def trigger_vacuum(self):
        if self.vacuum_timer <= 0.0:
            self.vacuum_timer = self.vacuum_cd
            self.vacuum_active_t = VACUUM_DURATION
            return True
        return False

    def move(self, dt: float, keys, obstacles):
        vx = (1 if keys[pygame.K_d] else 0) - (1 if keys[pygame.K_a] else 0)
        vy = (1 if keys[pygame.K_s] else 0) - (1 if keys[pygame.K_w] else 0)

        if self.is_dashing():
            nx, ny = self.dash_dir
            spd = DASH_SPEED
        else:
            nx, ny = vec_norm(vx, vy)
            spd = self.speed

        dx = nx * spd * dt
        dy = ny * spd * dt

        self.x += dx
        for ob in obstacles:
            self.x, self.y = resolve_circle_vs_rect(self.x, self.y, self.r, ob)

        self.y += dy
        for ob in obstacles:
            self.x, self.y = resolve_circle_vs_rect(self.x, self.y, self.r, ob)

        self.x, self.y = clamp_world(self.x, self.y, self.r)
        return vx, vy

    def gain_xp(self, amount: int) -> int:
        self.xp += amount
        gained = 0
        while self.xp >= self.xp_to_next:
            self.xp -= self.xp_to_next
            self.level += 1
            self.xp_to_next = self._xp_needed(self.level)
            gained += 1
        if gained > 0:
            self.upgrade_points += gained
        return gained

    def take_damage(self, dmg: float):
        if self.iframes > 0:
            return False
        self.hp -= dmg
        self.iframes = HIT_I_FRAMES
        return True

    def is_dead(self) -> bool:
        return self.hp <= 0

    def draw_body(self, screen, camx, camy):
        sx, sy = int(self.x - camx), int(self.y - camy)
        pygame.draw.circle(screen, (0, 0, 0), (sx + 4, sy + 7), self.r + 3)
        pygame.draw.circle(screen, (40, 60, 120), (sx, sy), self.r + 3)
        color = C_PLAYER if self.iframes <= 0 else C_PLAYER_HIT
        pygame.draw.circle(screen, color, (sx, sy), self.r)

    def draw_weapon(self, screen, camx, camy, aim_angle_rad: float):
        self.active().draw(screen, camx, camy, self.x, self.y, aim_angle_rad)


# -----------------------------
# UPGRADES (simple, kept)
# -----------------------------
class UpgradeMenu:
    def __init__(self, font, font_big, sprites):
        self.font = font
        self.font_big = font_big
        self.sprites = sprites
        self.active = False
        self.cards = []
        self.card_rects = []

    def open(self, game):
        self.active = True
        self.cards = self._roll(game)

    def _roll(self, game):
        p = game.player
        pool = []

        def add(title, desc_lines, icon, fn):
            pool.append({"title": title, "desc": desc_lines, "icon": icon, "fn": fn})

        add("Vacuum Cooldown -12%", [f"{p.vacuum_cd:.2f}s -> {max(4.0, p.vacuum_cd*0.88):.2f}s"], None,
            lambda g: setattr(g.player, "vacuum_cd", max(4.0, g.player.vacuum_cd * 0.88)))
        add("Bomb Cooldown -12%", [f"{p.bomb_cd:.2f}s -> {max(2.0, p.bomb_cd*0.88):.2f}s"], None,
            lambda g: setattr(g.player, "bomb_cd", max(2.0, g.player.bomb_cd * 0.88)))
        add("Bomb Damage +25", [f"{game.global_bomb_damage} -> {game.global_bomb_damage+25}"], None,
            lambda g: setattr(g, "global_bomb_damage", g.global_bomb_damage + 25))
        add("Dash Damage +12", [f"{game.global_dash_damage} -> {game.global_dash_damage+12}"], None,
            lambda g: setattr(g, "global_dash_damage", g.global_dash_damage + 12))
        add("Dash Cooldown -12%", [f"{p.dash_cooldown:.2f}s -> {max(0.25, p.dash_cooldown*0.88):.2f}s"], None,
            lambda g: setattr(g.player, "dash_cooldown", max(0.25, g.player.dash_cooldown * 0.88)))

        add("Crit Chance +5%", [f"{p.crit_chance*100:.0f}% -> {(p.crit_chance+0.05)*100:.0f}%"], None,
            lambda g: setattr(g.player, "crit_chance", clamp(g.player.crit_chance + 0.05, 0.0, 0.6)))
        add("Crit Mult +0.5x", [f"{p.crit_mult:.1f}x -> {p.crit_mult+0.5:.1f}x"], None,
            lambda g: setattr(g.player, "crit_mult", g.player.crit_mult + 0.5))
        add("XP Magnet +25%", [f"{p.xp_magnet:.2f}x -> {p.xp_magnet*1.25:.2f}x"], None,
            lambda g: setattr(g.player, "xp_magnet", g.player.xp_magnet * 1.25))
        add("Move Speed +10%", [f"{p.speed:.0f} -> {p.speed*1.10:.0f}"], None,
            lambda g: setattr(g.player, "speed", g.player.speed * 1.10))
        add("Max HP +20 (heal +20)", [f"{p.max_hp} -> {p.max_hp+20}"], None,
            lambda g: (setattr(g.player, "max_hp", g.player.max_hp + 20),
                       setattr(g.player, "hp", min(g.player.max_hp, g.player.hp + 20))))

        if "SMG" not in p.unlocked:
            add("Unlock: SMG", ["Fast fire, low dmg"], self.sprites["smg"],
                lambda g: g.player.add_weapon(SMG(self.sprites["smg"])))
        if "Shotgun" not in p.unlocked:
            add("Unlock: Shotgun", ["Burst close range"], self.sprites["shotgun"],
                lambda g: g.player.add_weapon(Shotgun(self.sprites["shotgun"])))
        if "Sniper" not in p.unlocked:
            add("Unlock: Sniper", ["Laser beam", "Penetrates"], self.sprites["sniper"],
                lambda g: g.player.add_weapon(Sniper(self.sprites["sniper"])))

        w = p.active()
        add(f"{w.name}: Damage +18%", [f"{w.damage} -> {int(w.damage*1.18)}"], w.sprite,
            lambda g: setattr(g.player.active(), "damage", int(g.player.active().damage * 1.18)))
        add(f"{w.name}: Cooldown -12%", [f"{w.cooldown:.2f}s -> {max(0.04, w.cooldown*0.88):.2f}s"], w.sprite,
            lambda g: setattr(g.player.active(), "cooldown", max(0.04, g.player.active().cooldown * 0.88)))

        random.shuffle(pool)
        return pool[:3]

    def choose(self, idx: int, game):
        if 0 <= idx < len(self.cards):
            self.cards[idx]["fn"](game)
        game.player.upgrade_points = max(0, game.player.upgrade_points - 1)
        self.active = False

    def handle_event(self, event, game):
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_TAB:
                self.active = False
            elif event.key in (pygame.K_1, pygame.K_KP1):
                self.choose(0, game)
            elif event.key in (pygame.K_2, pygame.K_KP2):
                self.choose(1, game)
            elif event.key in (pygame.K_3, pygame.K_KP3):
                self.choose(2, game)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = event.pos
            for i, r in enumerate(self.card_rects):
                if r.collidepoint(mx, my):
                    self.choose(i, game)
                    break

    def draw(self, screen, sw, sh):
        overlay = pygame.Surface((sw, sh), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 185))
        screen.blit(overlay, (0, 0))

        title = self.font_big.render("UPGRADES", True, C_TEXT)
        screen.blit(title, (sw // 2 - title.get_width() // 2, int(sh * 0.10)))
        hint = self.font.render("TAB close | 1/2/3 or CLICK", True, (220, 220, 230))
        screen.blit(hint, (sw // 2 - hint.get_width() // 2, int(sh * 0.10) + int(44 * UI_SCALE)))

        margin = int(28 * UI_SCALE)
        card_w = (sw - margin * 4) // 3
        card_h = int(sh * 0.46)
        y0 = int(sh * 0.26)

        self.card_rects = []
        mx, my = pygame.mouse.get_pos()

        for i, card in enumerate(self.cards):
            x0 = margin + i * (card_w + margin)
            rect = pygame.Rect(x0, y0, card_w, card_h)
            self.card_rects.append(rect)
            hover = rect.collidepoint(mx, my)

            draw_panel(screen, rect, radius=16, edge_w=3 if hover else 2)
            if hover:
                pygame.draw.rect(screen, (255, 220, 120), rect, 3, border_radius=16)

            badge = pygame.Rect(rect.x + int(14 * UI_SCALE), rect.y + int(14 * UI_SCALE), int(34 * UI_SCALE), int(34 * UI_SCALE))
            pygame.draw.rect(screen, (255, 220, 120), badge, border_radius=10)
            n = self.font.render(str(i + 1), True, (20, 20, 20))
            screen.blit(n, (badge.centerx - n.get_width() // 2, badge.centery - n.get_height() // 2))

            icon = card["icon"]
            if icon is not None:
                icon_big = pygame.transform.scale(icon, (icon.get_width() * 2, icon.get_height() * 2))
                icon_rot = pygame.transform.rotate(icon_big, -15)
                ir = icon_rot.get_rect(center=(rect.centerx, rect.y + int(92 * UI_SCALE)))
                screen.blit(icon_rot, ir)
            else:
                pygame.draw.circle(screen, (60, 70, 90), (rect.centerx, rect.y + int(92 * UI_SCALE)), int(28 * UI_SCALE))
                pygame.draw.circle(screen, (110, 120, 150), (rect.centerx, rect.y + int(92 * UI_SCALE)), int(28 * UI_SCALE), 2)

            t = self.font_big.render(card["title"], True, C_TEXT)
            screen.blit(t, (rect.centerx - t.get_width() // 2, rect.y + int(150 * UI_SCALE)))

            yy = rect.y + int(220 * UI_SCALE)
            for line in card["desc"]:
                s = self.font.render(line, True, (220, 220, 230))
                screen.blit(s, (rect.centerx - s.get_width() // 2, yy))
                yy += int(30 * UI_SCALE)


# -----------------------------
# GAME
# -----------------------------
class Game:
    def __init__(self, sw=1600, sh=900, fullscreen=False):
        pygame.init()
        pygame.mixer.init(frequency=44100, size=-16, channels=1, buffer=512)

        self.fullscreen = fullscreen
        self.windowed_size = (sw, sh)
        self.sw, self.sh = sw, sh
        self._create_display()
        pygame.display.set_caption("Survivor Proto")

        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont(None, FONT_SIZE)
        self.font_big = pygame.font.SysFont(None, int(36 * UI_SCALE))
        self.font_title = pygame.font.SysFont(None, int(58 * UI_SCALE))

        self.global_dash_damage = DASH_DAMAGE
        self.global_bomb_damage = BOMB_DAMAGE

        self.sprites = {
            "pistol": make_weapon_sprite("pistol"),
            "smg": make_weapon_sprite("smg"),
            "shotgun": make_weapon_sprite("shotgun"),
            "sniper": make_weapon_sprite("sniper"),
            "chest": make_chest_sprite(),
        }

        self.leaderboard = Leaderboard()

        # audio
        self.sfx_shoot = make_tone(880, 0.04, 0.18, wave="square")
        self.sfx_pick = make_tone(1320, 0.05, 0.16, wave="tri")
        self.sfx_hit = make_tone(220, 0.07, 0.22, wave="square")
        self.sfx_dash = make_tone(520, 0.06, 0.18, wave="tri")
        self.sfx_level = make_tone(660, 0.10, 0.18, wave="sine")
        self.sfx_sniper = make_tone(180, 0.18, 0.24, wave="square")
        self.sfx_chest = make_tone(980, 0.09, 0.18, wave="tri")
        self.sfx_bomb = make_tone(120, 0.18, 0.22, wave="tri")
        self.sfx_vac = make_tone(420, 0.16, 0.18, wave="sine")

        self.music = make_music_loop(seconds=12.0, volume=0.10)
        self.music.play(loops=-1)

        self.upgrade_menu = UpgradeMenu(self.font, self.font_big, self.sprites)

        self.show_stats_panel = False

        self.shake_t = 0.0
        self.shake_mag = 0.0
        self.shake_off = (0, 0)

        self.streak = 0
        self.streak_t = 0.0
        self.elite_timer = 18.0

        self.score = 0
        self.kills = 0
        self.time_survived = 0.0  # seconds

        # name entry on game over
        self.entering_name = False
        self.name_text = ""
        self.score_submitted = False

        # Menu state (rects se rellenan en draw_main_menu)
        self.at_menu = True
        self.menu_play_rect: pygame.Rect | None = None
        self.menu_quit_rect: pygame.Rect | None = None

        self._new_run()

    def _create_display(self):
        if self.fullscreen:
            self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
            info = pygame.display.Info()
            self.sw, self.sh = info.current_w, info.current_h
        else:
            self.screen = pygame.display.set_mode(self.windowed_size)
            self.sw, self.sh = self.windowed_size
        self.vignette = self._make_vignette(self.sw, self.sh)

    def toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        self._create_display()

    def _make_vignette(self, sw, sh):
        s = pygame.Surface((sw, sh), pygame.SRCALPHA)
        cx, cy = sw / 2, sh / 2
        maxd = math.hypot(cx, cy)
        for y in range(sh):
            for x in range(sw):
                d = math.hypot(x - cx, y - cy) / maxd
                a = int(clamp((d ** 1.9) * 150, 0, 150))
                s.set_at((x, y), (0, 0, 0, a))
        return s

    def _make_obstacles(self):
        obs = []
        rng = random.Random(7)
        for _ in range(22):
            w = rng.randint(120, 340)
            h = rng.randint(80, 280)
            x = rng.randint(120, WORLD_W - w - 120)
            y = rng.randint(120, WORLD_H - h - 120)
            obs.append(pygame.Rect(x, y, w, h))
        obs.append(pygame.Rect(WORLD_W // 2 - 320, WORLD_H // 2 - 50, 640, 100))
        return obs

    def _new_run(self):
        self.player = Player(self.sprites)
        self.enemies: list[Enemy] = []
        self.bullets: list[Bullet] = []
        self.e_bullets: list[EnemyBullet] = []
        self.xp_orbs: list[XPOrb] = []
        self.chests: list[Chest] = []
        self.bomb_waves: list[BombWave] = []
        self.sniper_beams = []

        self.elapsed = 0.0
        self.spawn_interval = SPAWN_INTERVAL_START
        self.spawn_timer = 0.0
        self.game_over = False
        self.paused = False

        self.obstacles = self._make_obstacles()
        self.camx = 0.0
        self.camy = 0.0

        self.toast_timer = 0.0
        self.toast_text = ""

        self.shake_t = 0.0
        self.shake_mag = 0.0
        self.shake_off = (0, 0)

        self.streak = 0
        self.streak_t = 0.0
        self.elite_timer = 18.0

        self.score = 0
        self.kills = 0
        self.time_survived = 0.0

        self.entering_name = False
        self.name_text = ""
        self.score_submitted = False

    def _start_game(self):
        """Llamado desde el menú principal para empezar una partida."""
        self.at_menu = False
        self._new_run()

    def toast(self, text, secs=1.1):
        self.toast_text = text
        self.toast_timer = secs

    def shake(self, mag, t=0.08):
        self.shake_mag = max(self.shake_mag, mag)
        self.shake_t = max(self.shake_t, t)

    def update_shake(self, dt):
        if self.shake_t > 0:
            self.shake_t = max(0.0, self.shake_t - dt)
            a = random.random() * math.tau
            m = self.shake_mag * (self.shake_t / 0.08)
            self.shake_off = (int(math.cos(a) * m), int(math.sin(a) * m))
        else:
            self.shake_off = (0, 0)
            self.shake_mag = 0.0

    def update_camera(self):
        target_x = clamp(self.player.x - self.sw / 2, 0, WORLD_W - self.sw)
        target_y = clamp(self.player.y - self.sh / 2, 0, WORLD_H - self.sh)
        self.camx += (target_x - self.camx) * 0.12
        self.camy += (target_y - self.camy) * 0.12

    def camera_rect(self):
        return pygame.Rect(int(self.camx), int(self.camy), self.sw, self.sh)

    def difficulty_update(self, dt):
        self.elapsed += dt
        self.spawn_interval = max(SPAWN_INTERVAL_MIN, SPAWN_INTERVAL_START - self.elapsed * DIFFICULTY_RAMP)

    def enemy_cap(self):
        return int(ENEMY_CAP_BASE + self.elapsed * ENEMY_CAP_RAMP)

    def spawn_enemy(self, force_elite=False):
        if len(self.enemies) >= self.enemy_cap():
            return

        cam = self.camera_rect()
        x, y = spawn_outside_camera(cam)

        t = self.elapsed
        base_hp = ENEMY_HP_BASE * (1.0 + 0.02 * t)
        base_spd = ENEMY_SPEED_BASE * (1.0 + 0.01 * t)
        pr_shooter = clamp(0.06 + t * 0.0009, 0.06, 0.18)

        r = random.random()
        if force_elite:
            kind = "tank"
            hp = base_hp * 4.2
            spd = base_spd * 0.95
            elite = True
        elif r < pr_shooter:
            kind = "shooter"
            hp = base_hp * 1.1
            spd = base_spd * 0.9
            elite = False
        elif r < clamp(0.14 + t * 0.0012, 0.14, 0.28):
            kind = "runner"
            hp = base_hp * 0.7
            spd = base_spd * 1.45
            elite = False
        elif r < clamp(0.26 + t * 0.0011, 0.26, 0.48):
            kind = "tank"
            hp = base_hp * 2.4
            spd = base_spd * 0.78
            elite = False
        else:
            kind = "normal"
            hp = base_hp
            spd = base_spd
            elite = False

        self.enemies.append(Enemy(x, y, hp, spd, kind, elite=elite, shoot_t=random.uniform(0.2, 1.4)))

    def spawn_bullet(self, x, y, vx, vy, dmg):
        if random.random() < self.player.crit_chance and dmg < 5000:
            dmg = int(dmg * self.player.crit_mult)
        self.bullets.append(Bullet(x, y, vx, vy, dmg))

    def spawn_enemy_bullet(self, x, y, vx, vy, dmg=E_BULLET_DMG):
        self.e_bullets.append(EnemyBullet(x, y, vx, vy, dmg=dmg))

    def nearest_enemy(self):
        if not self.enemies:
            return None
        px, py = self.player.x, self.player.y
        best, bestd = None, 1e18
        for e in self.enemies:
            dx, dy = e.x - px, e.y - py
            d2 = dx * dx + dy * dy
            if d2 < bestd:
                bestd = d2
                best = e
        return best

    def aim_angle(self):
        if self.player.auto_aim and self.enemies:
            e = self.nearest_enemy()
            if e is not None:
                return math.atan2(e.y - self.player.y, e.x - self.player.x)
        mx, my = pygame.mouse.get_pos()
        wx, wy = mx + self.camx, my + self.camy
        return math.atan2(wy - self.player.y, wx - self.player.x)

    def should_fire(self):
        if self.upgrade_menu.active or self.game_over or self.paused or self.entering_name:
            return False
        if self.player.auto_fire:
            return self.nearest_enemy() is not None
        return pygame.mouse.get_pressed(3)[0]

    def try_fire_active_weapon(self, aim_angle):
        w = self.player.active()
        if not w.can_fire():
            return
        dx, dy = math.cos(aim_angle), math.sin(aim_angle)
        w.fire(self, self.player.x, self.player.y, dx, dy)

    def trigger_bomb(self):
        if self.player.trigger_bomb():
            self.bomb_waves.append(BombWave(self.player.x, self.player.y))
            self.sfx_bomb.play()
            self.shake(2.2, t=0.14)
            for e in self.enemies:
                if e.alive and circle_collide(self.player.x, self.player.y, BOMB_RADIUS, e.x, e.y, e.r):
                    e.take_damage(self.global_bomb_damage)

    def trigger_vacuum(self):
        if self.player.trigger_vacuum():
            self.sfx_vac.play()
            self.toast("VACUUM!", 0.9)

    def update_playing(self, dt):
        self.update_shake(dt)
        self.time_survived += dt
        # time score
        self.score += int(2.0 * dt * 60) // 2  # ~60 points per 30s (smooth-ish)

        keys = pygame.key.get_pressed()
        self.player.update_timers(dt)

        self.streak_t = max(0.0, self.streak_t - dt)
        if self.streak_t <= 0.0:
            self.streak = max(0, self.streak - 1)

        vx, vy = self.player.move(dt, keys, self.obstacles)

        if keys[pygame.K_SPACE]:
            if self.player.start_dash((vx, vy)):
                self.sfx_dash.play()
                self.shake(1.2)

        if keys[pygame.K_q]:
            self.trigger_bomb()
        if keys[pygame.K_v]:
            self.trigger_vacuum()

        self.update_camera()
        self.difficulty_update(dt)

        self.elite_timer -= dt
        if self.elite_timer <= 0.0:
            self.spawn_enemy(force_elite=True)
            self.toast("ELITE INCOMING!", 1.2)
            self.elite_timer = random.uniform(20.0, 30.0)

        self.spawn_timer += dt
        while self.spawn_timer >= self.spawn_interval:
            self.spawn_timer -= self.spawn_interval
            self.spawn_enemy()

        aim = self.aim_angle()
        if self.should_fire():
            self.try_fire_active_weapon(aim)

        # enemies + shooter fire
        for e in self.enemies:
            e.update(dt, self.player.x, self.player.y, self.obstacles)
            if e.kind == "shooter":
                e.shoot_t -= dt
                if e.shoot_t <= 0.0:
                    e.shoot_t = E_SHOOT_CD * random.uniform(0.85, 1.20)
                    dx, dy = self.player.x - e.x, self.player.y - e.y
                    nx, ny = vec_norm(dx, dy)
                    self.spawn_enemy_bullet(
                        e.x + nx * (e.r + 6),
                        e.y + ny * (e.r + 6),
                        nx * E_BULLET_SPEED,
                        ny * E_BULLET_SPEED,
                        dmg=E_BULLET_DMG if not e.elite else int(E_BULLET_DMG * 1.35),
                    )

        for b in self.bullets:
            b.update(dt, self.obstacles)
        for eb in self.e_bullets:
            eb.update(dt, self.obstacles)
        for wv in self.bomb_waves:
            wv.update(dt)

        for beam in self.sniper_beams:
            beam["t"] -= dt
        self.sniper_beams = [b for b in self.sniper_beams if b["t"] > 0]

        # dash kills
        if self.player.is_dashing():
            pr = self.player.r + 6
            for e in self.enemies:
                if not e.alive:
                    continue
                if circle_collide(self.player.x, self.player.y, pr, e.x, e.y, e.r):
                    eid = id(e)
                    if self.player.dash_hit_timers.get(eid, 0.0) <= 0.0:
                        e.take_damage(self.global_dash_damage)
                        self.player.dash_hit_timers[eid] = DASH_HIT_COOLDOWN
                        self.shake(0.6, t=0.06)

        # bullets -> enemies
        kills = 0
        for b in self.bullets:
            if not b.alive:
                continue
            for e in self.enemies:
                if e.alive and circle_collide(b.x, b.y, b.r, e.x, e.y, e.r):
                    e.take_damage(b.dmg)
                    b.alive = False
                    break

        # enemy bullets -> player
        for eb in self.e_bullets:
            if eb.alive and circle_collide(self.player.x, self.player.y, self.player.r, eb.x, eb.y, eb.r):
                eb.alive = False
                if self.player.take_damage(eb.dmg):
                    self.sfx_hit.play()
                    self.shake(2.0, t=0.10)

        # drops + streak bonus + score
        for e in self.enemies:
            if not e.alive:
                kills += 1
                self.kills += 1

                # score per kill (scaled by enemy type)
                base = 40
                if e.kind == "runner":
                    base = 30
                elif e.kind == "tank":
                    base = 55
                elif e.kind == "shooter":
                    base = 45
                if e.elite:
                    base = 140
                self.score += base + int(0.6 * self.streak)

                self.streak = min(20, self.streak + 1)
                self.streak_t = 2.2

                mult = 1.0 + 0.02 * self.streak

                def drop(value, r):
                    self.xp_orbs.append(XPOrb(e.x, e.y, value=int(value * mult), r=r))

                if e.elite:
                    drop(70, 14)
                    drop(35, 12)
                elif e.kind == "tank":
                    drop(35, 12)
                elif e.kind == "runner":
                    drop(15, 10)
                elif e.kind == "shooter":
                    drop(18, 10)
                else:
                    if random.random() < 0.14:
                        drop(25, 11)
                    else:
                        drop(10, 8)

                if random.random() < (0.028 + (0.010 if e.elite else 0.0)):
                    self.chests.append(Chest(e.x, e.y))

        if kills > 0:
            self.shake(min(2.0, 0.4 + kills * 0.10), t=0.10)

        # contact damage
        touching = 0
        for e in self.enemies:
            if e.alive and circle_collide(self.player.x, self.player.y, self.player.r, e.x, e.y, e.r):
                touching += 1
        if touching > 0 and self.player.take_damage(ENEMY_CONTACT_DPS * touching * dt):
            self.sfx_hit.play()
            self.shake(2.2, t=0.12)

        # vacuum pull
        if self.player.vacuum_active_t > 0:
            for orb in self.xp_orbs:
                if not orb.alive:
                    continue
                dx, dy = self.player.x - orb.x, self.player.y - orb.y
                nx, ny = vec_norm(dx, dy)
                orb.x += nx * VACUUM_PULL_SPEED * dt
                orb.y += ny * VACUUM_PULL_SPEED * dt

        # pickup XP/chest + score
        pickup_r = XP_PICKUP_RADIUS * self.player.xp_magnet
        for orb in self.xp_orbs:
            if orb.alive and circle_collide(self.player.x, self.player.y, pickup_r, orb.x, orb.y, orb.r):
                orb.alive = False
                self.sfx_pick.play()
                gained = self.player.gain_xp(orb.value)
                self.score += orb.value  # XP contributes to score
                if gained > 0:
                    self.sfx_level.play()
                    self.toast(f"+{gained} upgrade (TAB)", 1.0)

        for c in self.chests:
            if c.alive and circle_collide(self.player.x, self.player.y, pickup_r, c.x, c.y, c.r):
                c.alive = False
                self.player.upgrade_points += 1
                self.score += 120
                self.sfx_chest.play()
                self.toast("+1 upgrade (CHEST)", 1.0)
                self.shake(2.0, t=0.10)

        # cleanup
        self.enemies = [e for e in self.enemies if e.alive]
        self.bullets = [b for b in self.bullets if b.alive]
        self.e_bullets = [b for b in self.e_bullets if b.alive]
        self.xp_orbs = [o for o in self.xp_orbs if o.alive]
        self.chests = [c for c in self.chests if c.alive]
        self.bomb_waves = [w for w in self.bomb_waves if w.alive]

        if self.toast_timer > 0:
            self.toast_timer = max(0.0, self.toast_timer - dt)

        if self.player.is_dead():
            self.game_over = True
            self.entering_name = True
            self.score_submitted = False

    # -----------------------------
    # DRAW
    # -----------------------------
    def draw_background(self):
        self.screen.fill(C_BG_1)
        pygame.draw.circle(self.screen, C_BG_2, (self.sw // 2, self.sh // 2), int(min(self.sw, self.sh) * 0.62))
        pygame.draw.circle(self.screen, (24, 26, 36), (self.sw // 2, self.sh // 2), int(min(self.sw, self.sh) * 0.40))
        grid = 80
        start_x = int(self.camx // grid) * grid
        start_y = int(self.camy // grid) * grid
        for x in range(start_x, int(self.camx) + self.sw + grid, grid):
            pygame.draw.line(self.screen, C_GRID, (x - self.camx, 0), (x - self.camx, self.sh), 1)
        for y in range(start_y, int(self.camy) + self.sh + grid, grid):
            pygame.draw.line(self.screen, C_GRID, (0, y - self.camy), (self.sw, y - self.camy), 1)

    def draw_obstacles(self):
        for ob in self.obstacles:
            r = pygame.Rect(ob.x - self.camx, ob.y - self.camy, ob.w, ob.h)
            shadow = pygame.Rect(r.x + 6, r.y + 8, r.w, r.h)
            pygame.draw.rect(self.screen, (0, 0, 0), shadow, border_radius=10)
            pygame.draw.rect(self.screen, C_OBS_FILL, r, border_radius=10)
            pygame.draw.rect(self.screen, C_OBS_EDGE, r, 3, border_radius=10)

    def draw_compact_hud_topleft(self):
        # compact + neat: HP + XP + LV + SCORE
        pad = int(12 * UI_SCALE)
        w = int(260 * UI_SCALE)
        h = int(92 * UI_SCALE)
        rect = pygame.Rect(pad, pad, w, h)
        draw_panel(self.screen, rect, radius=14, edge_w=2)

        x = rect.x + int(12 * UI_SCALE)
        y = rect.y + int(10 * UI_SCALE)

        # HP line
        hp_label = self.font.render("HP", True, C_TEXT)
        self.screen.blit(hp_label, (x, y))
        bar_x = x + int(34 * UI_SCALE)
        bar_y = y + int(2 * UI_SCALE)
        bar_w = w - int(110 * UI_SCALE)
        bar_h = int(12 * UI_SCALE)
        draw_bar(self.screen, bar_x, bar_y, bar_w, bar_h, self.player.hp / self.player.max_hp, (90, 200, 120))
        hp_num = self.font.render(f"{int(self.player.hp)}/{self.player.max_hp}", True, C_TEXT)
        self.screen.blit(hp_num, (rect.right - hp_num.get_width() - int(10 * UI_SCALE), y))

        # XP line
        y2 = y + int(26 * UI_SCALE)
        xp_label = self.font.render("XP", True, C_TEXT)
        self.screen.blit(xp_label, (x, y2))
        draw_bar(self.screen, bar_x, y2 + int(2 * UI_SCALE), bar_w, bar_h, self.player.xp / self.player.xp_to_next, (120, 120, 240))
        xp_num = self.font.render(f"{self.player.xp}/{self.player.xp_to_next}", True, C_TEXT)
        self.screen.blit(xp_num, (rect.right - xp_num.get_width() - int(10 * UI_SCALE), y2))

        # Bottom row: LV + SCORE
        y3 = rect.y + int(64 * UI_SCALE)
        lv = self.font.render(f"LV {self.player.level}", True, C_TEXT)
        sc = self.font.render(f"SCORE {self.score}", True, C_TEXT)
        self.screen.blit(lv, (x, y3))
        self.screen.blit(sc, (rect.right - sc.get_width() - int(10 * UI_SCALE), y3))

    def draw_stats_panel(self):
        # toggled by T (smaller / neat / aligned)
        w = int(520 * UI_SCALE)
        h = int(300 * UI_SCALE)
        rect = pygame.Rect(int(14 * UI_SCALE), int(120 * UI_SCALE), w, h)
        draw_panel(self.screen, rect, radius=16, edge_w=2)

        x = rect.x + int(14 * UI_SCALE)
        y = rect.y + int(12 * UI_SCALE)

        title = self.font_big.render("STATS  (T)", True, C_TEXT)
        self.screen.blit(title, (x, y))
        y += int(44 * UI_SCALE)

        wpn = self.player.active()
        dmg_str = "INF" if isinstance(wpn, Sniper) else str(wpn.damage)

        lines = [
            f"Time: {int(self.time_survived)}s    Kills: {self.kills}    Streak: {self.streak}",
            f"Enemies: {len(self.enemies)}/{self.enemy_cap()}    Spawn: {self.spawn_interval:.2f}s",
            f"Auto-Fire(E): {'ON' if self.player.auto_fire else 'OFF'}    Auto-Aim(R): {'ON' if self.player.auto_aim else 'OFF'}",
            f"Crit: {self.player.crit_chance*100:.0f}%  x{self.player.crit_mult:.1f}    Magnet: {self.player.xp_magnet:.2f}x",
            f"Dash DMG: {self.global_dash_damage}  CD: {self.player.dash_cooldown:.2f}s",
            f"Bomb DMG: {self.global_bomb_damage}  CD: {self.player.bomb_cd:.2f}s",
            f"Vacuum CD: {self.player.vacuum_cd:.2f}s  Active: {self.player.vacuum_active_t:.1f}s",
            f"Weapon: {wpn.name}  DMG: {dmg_str}  CD: {wpn.cooldown:.2f}s",
            f"Upgrades: {self.player.upgrade_points} (TAB)",
        ]

        for line in lines:
            t = self.font.render(line, True, C_TEXT)
            self.screen.blit(t, (x, y))
            y += int(24 * UI_SCALE)

    def draw_weapon_row(self):
        # bottom-right icons
        pad = int(12 * UI_SCALE)
        size = int(50 * UI_SCALE)
        x = self.sw - pad - size
        y = self.sh - pad - size
        for idx in range(3, -1, -1):
            rect = pygame.Rect(x, y, size, size)
            pygame.draw.rect(self.screen, (20, 22, 30), rect, border_radius=14)
            active = (idx == self.player.active_weapon)
            pygame.draw.rect(self.screen, (255, 220, 120) if active else (110, 115, 140), rect, 4 if active else 3, border_radius=14)

            if idx < len(self.player.weapons):
                spr = pygame.transform.scale(self.player.weapons[idx].sprite, (int(54 * UI_SCALE), int(23 * UI_SCALE)))
                rr = spr.get_rect(center=rect.center)
                self.screen.blit(spr, rr)

            key = self.font.render(str(idx + 1), True, C_TEXT)
            self.screen.blit(key, (rect.x + int(8 * UI_SCALE), rect.y + int(6 * UI_SCALE)))
            y -= (size + int(10 * UI_SCALE))

    def draw_player_cooldowns_above(self):
        sx = int(self.player.x - self.camx)
        sy = int(self.player.y - self.camy)
        w, h = int(70 * UI_SCALE), int(9 * UI_SCALE)

        def cool_ratio(timer, cd):
            return 0.0 if timer <= 0 else clamp(timer / cd, 0.0, 1.0)

        # stacked bars: Vacuum / Bomb / Dash
        y0 = sy - self.player.r - int(56 * UI_SCALE)
        ratio = cool_ratio(self.player.vacuum_timer, self.player.vacuum_cd)
        draw_bar(self.screen, sx - w // 2, y0, w, h, 1.0 - ratio, (140, 255, 200))
        self.screen.blit(self.font.render("V", True, C_TEXT), (sx - w // 2 - int(20 * UI_SCALE), y0 - int(3 * UI_SCALE)))

        y1 = y0 + int(14 * UI_SCALE)
        ratio = cool_ratio(self.player.bomb_timer, self.player.bomb_cd)
        draw_bar(self.screen, sx - w // 2, y1, w, h, 1.0 - ratio, (255, 190, 90))
        self.screen.blit(self.font.render("Q", True, C_TEXT), (sx - w // 2 - int(20 * UI_SCALE), y1 - int(3 * UI_SCALE)))

        y2 = y1 + int(14 * UI_SCALE)
        ratio = cool_ratio(self.player.dash_cooldown_timer, self.player.dash_cooldown)
        draw_bar(self.screen, sx - w // 2, y2, w, h, 1.0 - ratio, (120, 210, 255))
        self.screen.blit(self.font.render("SP", True, C_TEXT), (sx - w // 2 - int(28 * UI_SCALE), y2 - int(3 * UI_SCALE)))

    def draw_main_menu(self):
        """Pantalla de inicio: título + PLAY + QUIT + top scores."""
        overlay = pygame.Surface((self.sw, self.sh), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 200))
        self.screen.blit(overlay, (0, 0))

        cx = self.sw // 2

        # Título
        title = self.font_title.render("TANK SURVIVOR", True, C_TEXT)
        self.screen.blit(title, (cx - title.get_width() // 2, int(self.sh * 0.16)))

        sub = self.font.render(
            "a diep.io-inspired pygame prototype", True, (170, 170, 195)
        )
        self.screen.blit(sub, (cx - sub.get_width() // 2, int(self.sh * 0.16) + int(70 * UI_SCALE)))

        # PLAY
        bw, bh = int(280 * UI_SCALE), int(60 * UI_SCALE)
        self.menu_play_rect = pygame.Rect(cx - bw // 2, int(self.sh * 0.40), bw, bh)
        mx, my = pygame.mouse.get_pos()
        hov_p = self.menu_play_rect.collidepoint(mx, my)
        bg_p = (90, 200, 120) if hov_p else (55, 145, 85)
        pygame.draw.rect(self.screen, bg_p, self.menu_play_rect, border_radius=14)
        pygame.draw.rect(self.screen, (210, 235, 220), self.menu_play_rect, 2, border_radius=14)
        pt = self.font_big.render("PLAY", True, (255, 255, 255))
        self.screen.blit(pt, (
            self.menu_play_rect.centerx - pt.get_width() // 2,
            self.menu_play_rect.centery - pt.get_height() // 2,
        ))

        # QUIT
        qw, qh = int(180 * UI_SCALE), int(44 * UI_SCALE)
        self.menu_quit_rect = pygame.Rect(
            cx - qw // 2, self.menu_play_rect.bottom + int(18 * UI_SCALE), qw, qh
        )
        hov_q = self.menu_quit_rect.collidepoint(mx, my)
        bg_q = (110, 110, 130) if hov_q else (55, 55, 70)
        pygame.draw.rect(self.screen, bg_q, self.menu_quit_rect, border_radius=10)
        pygame.draw.rect(self.screen, (175, 175, 200), self.menu_quit_rect, 2, border_radius=10)
        qt = self.font.render("QUIT", True, C_TEXT)
        self.screen.blit(qt, (
            self.menu_quit_rect.centerx - qt.get_width() // 2,
            self.menu_quit_rect.centery - qt.get_height() // 2,
        ))

        # Leaderboard preview (top 5)
        if self.leaderboard.entries:
            ly = int(self.sh * 0.66)
            t = self.font_big.render("HIGH SCORES", True, (230, 230, 245))
            self.screen.blit(t, (cx - t.get_width() // 2, ly))
            row_h = int(28 * UI_SCALE)
            for i, e in enumerate(self.leaderboard.entries[:5]):
                line = self.font.render(
                    f"{i+1}. {e['name']:<14}  {e['score']}", True, C_TEXT
                )
                self.screen.blit(line, (
                    cx - line.get_width() // 2,
                    ly + int(44 * UI_SCALE) + i * row_h,
                ))

        # Hint
        hint = self.font.render(
            "Click PLAY  ·  SPACE/ENTER to start  ·  ESC quit", True, (160, 160, 185)
        )
        self.screen.blit(hint, (cx - hint.get_width() // 2, self.sh - int(36 * UI_SCALE)))

    def draw_game_over_and_leaderboard(self):
        overlay = pygame.Surface((self.sw, self.sh), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 200))
        self.screen.blit(overlay, (0, 0))

        title = self.font_title.render("GAME OVER", True, C_TEXT)
        self.screen.blit(title, (self.sw // 2 - title.get_width() // 2, int(self.sh * 0.16)))

        sub = self.font_big.render(f"SCORE {self.score}", True, C_TEXT)
        self.screen.blit(sub, (self.sw // 2 - sub.get_width() // 2, int(self.sh * 0.16) + int(70 * UI_SCALE)))

        hint = self.font.render("Type name + ENTER to submit | R restart | ESC quit", True, C_TEXT)
        self.screen.blit(hint, (self.sw // 2 - hint.get_width() // 2, int(self.sh * 0.16) + int(112 * UI_SCALE)))

        # name input box
        box_w = int(360 * UI_SCALE)
        box_h = int(46 * UI_SCALE)
        box = pygame.Rect(self.sw // 2 - box_w // 2, int(self.sh * 0.16) + int(150 * UI_SCALE), box_w, box_h)
        draw_panel(self.screen, box, radius=12, edge_w=2)
        pygame.draw.rect(self.screen, (255, 220, 120), box, 2, border_radius=12)

        name_disp = (self.name_text if self.name_text else "YOUR NAME")
        caret = "|" if (pygame.time.get_ticks() // 350) % 2 == 0 else ""
        txt = self.font_big.render(name_disp + (caret if self.entering_name else ""), True, C_TEXT if self.name_text else (180, 180, 190))
        self.screen.blit(txt, (box.centerx - txt.get_width() // 2, box.centery - txt.get_height() // 2))

        # leaderboard panel
        lb_w = int(520 * UI_SCALE)
        lb_h = int(340 * UI_SCALE)
        lb = pygame.Rect(self.sw // 2 - lb_w // 2, int(self.sh * 0.16) + int(220 * UI_SCALE), lb_w, lb_h)
        draw_panel(self.screen, lb, radius=16, edge_w=2)

        t = self.font_big.render("LEADERBOARD", True, C_TEXT)
        self.screen.blit(t, (lb.x + int(16 * UI_SCALE), lb.y + int(14 * UI_SCALE)))

        y = lb.y + int(62 * UI_SCALE)
        entries = self.leaderboard.entries
        if not entries:
            empty = self.font.render("No scores yet. Be the first.", True, C_TEXT)
            self.screen.blit(empty, (lb.centerx - empty.get_width() // 2, y))
        else:
            for i, e in enumerate(entries, start=1):
                line = self.font.render(f"{i:>2}. {e['name']:<16}  {e['score']}", True, C_TEXT)
                self.screen.blit(line, (lb.x + int(18 * UI_SCALE), y))
                y += int(26 * UI_SCALE)

        if self.score_submitted:
            ok = self.font.render("Saved!", True, (200, 255, 220))
            self.screen.blit(ok, (self.sw // 2 - ok.get_width() // 2, lb.bottom + int(14 * UI_SCALE)))

    def draw_play(self):
        self.draw_background()
        self.draw_obstacles()

        aim = self.aim_angle()
        aw = self.player.active()

        if isinstance(aw, Sniper):
            aw.draw_preview(self.screen, self.camx, self.camy, self.player.x, self.player.y, aim, self.obstacles)

        # fired beams
        for beam in self.sniper_beams:
            sx, sy, ex, ey, t = beam["sx"], beam["sy"], beam["ex"], beam["ey"], beam["t"]
            x0, y0 = int(sx - self.camx), int(sy - self.camy)
            x1, y1 = int(ex - self.camx), int(ey - self.camy)
            thick = 10 if t > 0.06 else 6
            pygame.draw.line(self.screen, (255, 190, 190), (x0, y0), (x1, y1), thick)
            pygame.draw.line(self.screen, C_LASER, (x0, y0), (x1, y1), 2)

        for wv in self.bomb_waves:
            wv.draw(self.screen, self.camx, self.camy)
        for c in self.chests:
            c.draw(self.screen, self.camx, self.camy, self.sprites["chest"])
        for orb in self.xp_orbs:
            orb.draw(self.screen, self.camx, self.camy)
        for b in self.bullets:
            b.draw(self.screen, self.camx, self.camy)
        for eb in self.e_bullets:
            eb.draw(self.screen, self.camx, self.camy)
        for e in self.enemies:
            e.draw(self.screen, self.camx, self.camy)

        self.player.draw_weapon(self.screen, self.camx, self.camy, aim)
        self.player.draw_body(self.screen, self.camx, self.camy)

        mx, my = pygame.mouse.get_pos()
        pygame.draw.circle(self.screen, (240, 240, 240), (mx, my), int(7 * UI_SCALE), 1)

        self.draw_player_cooldowns_above()
        self.draw_weapon_row()
        self.draw_compact_hud_topleft()

        if self.show_stats_panel and (not self.upgrade_menu.active) and (not self.game_over):
            self.draw_stats_panel()

        if self.toast_timer > 0 and self.toast_text:
            t = self.font.render(self.toast_text, True, C_TEXT)
            self.screen.blit(t, (self.sw // 2 - t.get_width() // 2, int(12 * UI_SCALE)))

        self.screen.blit(self.vignette, (0, 0))

        if self.upgrade_menu.active:
            self.upgrade_menu.draw(self.screen, self.sw, self.sh)

        if self.game_over:
            self.draw_game_over_and_leaderboard()

        if self.at_menu:
            self.draw_main_menu()

        pygame.display.flip()

    # -----------------------------
    # EVENTS
    # -----------------------------
    def handle_name_input(self, event):
        if event.type != pygame.KEYDOWN:
            return
        if event.key == pygame.K_RETURN:
            if not self.score_submitted:
                self.leaderboard.submit(self.name_text, self.score)
                self.score_submitted = True
                self.entering_name = False
            return
        if event.key == pygame.K_BACKSPACE:
            self.name_text = self.name_text[:-1]
            return
        if event.key == pygame.K_ESCAPE:
            pygame.quit()
            sys.exit()

        ch = event.unicode
        if ch and ch.isprintable():
            # allow letters/numbers/space/_-
            if ch.isalnum() or ch in (" ", "_", "-"):
                if len(self.name_text) < 16:
                    self.name_text += ch

    def handle_events(self):
        dt = 0.0  # not needed here
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()

            # global fullscreen toggle
            if event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN and (pygame.key.get_mods() & pygame.KMOD_ALT):
                self.toggle_fullscreen()
                continue

            # Main menu: gate everything else.
            if self.at_menu:
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        pygame.quit(); sys.exit()
                    if event.key in (pygame.K_SPACE, pygame.K_RETURN):
                        self._start_game()
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if self.menu_play_rect and self.menu_play_rect.collidepoint(event.pos):
                        self._start_game()
                    elif self.menu_quit_rect and self.menu_quit_rect.collidepoint(event.pos):
                        pygame.quit(); sys.exit()
                continue

            if self.game_over:
                # name entry + restart/quit
                if self.entering_name:
                    self.handle_name_input(event)
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_r:
                        self._new_run()
                    if event.key == pygame.K_t:
                        self.show_stats_panel = not self.show_stats_panel
                continue

            if self.upgrade_menu.active:
                self.upgrade_menu.handle_event(event, self)
                continue

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    pygame.quit()
                    sys.exit()
                if event.key == pygame.K_p:
                    self.paused = not self.paused
                if event.key == pygame.K_e:
                    self.player.auto_fire = not self.player.auto_fire
                    self.toast(f"Auto-Fire: {'ON' if self.player.auto_fire else 'OFF'}", 0.8)
                if event.key == pygame.K_r:
                    self.player.auto_aim = not self.player.auto_aim
                    self.toast(f"Auto-Aim: {'ON' if self.player.auto_aim else 'OFF'}", 0.8)
                if event.key == pygame.K_t:
                    self.show_stats_panel = not self.show_stats_panel
                if event.key == pygame.K_TAB and (self.player.upgrade_points > 0):
                    self.upgrade_menu.open(self)
                if event.key == pygame.K_1:
                    self.player.set_active_by_index(0)
                if event.key == pygame.K_2:
                    self.player.set_active_by_index(1)
                if event.key == pygame.K_3:
                    self.player.set_active_by_index(2)
                if event.key == pygame.K_4:
                    self.player.set_active_by_index(3)

    def run(self):
        while True:
            dt = self.clock.tick(FPS) / 1000.0
            self.handle_events()

            if (not self.paused and not self.game_over
                    and not self.upgrade_menu.active and not self.at_menu):
                self.update_playing(dt)

            offx, offy = self.shake_off
            self.camx += offx
            self.camy += offy
            self.draw_play()
            self.camx -= offx
            self.camy -= offy


if __name__ == "__main__":
    Game(sw=1600, sh=900, fullscreen=False).run()
