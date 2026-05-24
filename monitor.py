"""
Visual monitor for the head tracker.
Run alongside headless.py - listens on UDP and displays head position.

    python monitor.py
"""

import socket
import json
import threading
import math
import time
import sys

import pygame

UDP_PORT   = 9877
HEADLESS_HOST = "127.0.0.1"
HEADLESS_PORT = 9876

# Range to display (meters from screen center)
DISPLAY_RANGE_X = 0.5
DISPLAY_RANGE_Y = 0.35

BG          = (12,  12,  18)
GRID        = (30,  30,  45)
DOT_ACTIVE  = (80,  220, 120)
DOT_IDLE    = (60,  60,  80)
TEXT_COLOR  = (200, 200, 220)
LABEL_COLOR = (80,  80,  110)
ACCENT      = (100, 160, 255)


class State:
    def __init__(self):
        self.x = 0.0
        self.y = 0.0
        self.z = 1.8
        self.active = False
        self._lock = threading.Lock()

    def update(self, x, y, z, active):
        with self._lock:
            self.x, self.y, self.z, self.active = x, y, z, active

    def get(self):
        with self._lock:
            return self.x, self.y, self.z, self.active


def udp_listener(state: State, port: int):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", port))
    sock.settimeout(0.1)
    while True:
        try:
            data, _ = sock.recvfrom(256)
            msg = json.loads(data)
            state.update(
                float(msg.get("x", 0)),
                float(msg.get("y", 0)),
                float(msg.get("z", 1.8)),
                bool(msg.get("active", False)),
            )
        except (socket.timeout, json.JSONDecodeError):
            pass


def draw_grid(surf, cx, cy, w, h, step_m, range_x, range_y):
    px_per_m = w / (2 * range_x)

    # vertical lines
    x = -range_x
    while x <= range_x + 0.001:
        sx = int(cx + x * px_per_m)
        pygame.draw.line(surf, GRID, (sx, cy - h//2), (sx, cy + h//2), 1)
        x += step_m

    # horizontal lines
    y = -range_y
    while y <= range_y + 0.001:
        sy = int(cy - y * px_per_m)
        pygame.draw.line(surf, GRID, (cx - w//2, sy), (cx + w//2, sy), 1)
        y += step_m

    # axes
    pygame.draw.line(surf, (50, 50, 70), (cx - w//2, cy), (cx + w//2, cy), 1)
    pygame.draw.line(surf, (50, 50, 70), (cx, cy - h//2), (cx, cy + h//2), 1)


def world_to_screen(vx, vy, cx, cy, w, h, range_x, range_y):
    px = cx + vx / range_x * (w // 2)
    py = cy - vy / range_y * (h // 2)
    return int(px), int(py)


def main():
    pygame.init()
    SW, SH = 900, 500
    screen = pygame.display.set_mode((SW, SH), pygame.RESIZABLE)
    pygame.display.set_caption("Head Tracker Monitor")
    clock  = pygame.time.Clock()

    font_large  = pygame.font.SysFont("monospace", 72, bold=True)
    font_med    = pygame.font.SysFont("monospace", 36)
    font_small  = pygame.font.SysFont("monospace", 22)

    state = State()

    # Start UDP listener - receives from headless.py which forwards here
    # We patch headless to also send to port 9877, OR we just read from 9876
    # by binding a second socket (UDP multicast not needed - just re-bind)
    t = threading.Thread(target=udp_listener, args=(state, UDP_PORT), daemon=True)
    t.start()

    # Viewport: XY panel takes left 2/3, Z bar takes right 1/3
    PAD   = 40
    panel_w = int(SW * 0.62) - PAD * 2
    panel_h = SH - PAD * 2 - 120   # leave room for text at bottom
    panel_x = PAD + panel_w // 2
    panel_y = PAD + 80 + panel_h // 2

    trail = []

    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); return
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, pygame.K_q):
                    pygame.quit(); return

        screen.fill(BG)

        x, y, z, active = state.get()

        # ── Title ────────────────────────────────────────────────────────────
        title = font_small.render("HEAD TRACKER MONITOR  //  press Q to quit", True, LABEL_COLOR)
        screen.blit(title, (PAD, PAD))

        # ── XY viewport ──────────────────────────────────────────────────────
        viewport_rect = pygame.Rect(PAD, PAD + 60, panel_w, panel_h)
        pygame.draw.rect(screen, (20, 20, 32), viewport_rect, border_radius=8)
        pygame.draw.rect(screen, GRID, viewport_rect, 1, border_radius=8)

        draw_grid(screen, panel_x, panel_y, panel_w - 4, panel_h - 4, 0.1, DISPLAY_RANGE_X, DISPLAY_RANGE_Y)

        # Screen center marker
        pygame.draw.circle(screen, (40, 40, 60), (panel_x, panel_y), 8)
        pygame.draw.circle(screen, (60, 60, 90), (panel_x, panel_y), 8, 1)

        # Trail
        dot_x, dot_y = world_to_screen(x, y, panel_x, panel_y,
                                        panel_w, panel_h,
                                        DISPLAY_RANGE_X, DISPLAY_RANGE_Y)
        trail.append((dot_x, dot_y))
        if len(trail) > 40:
            trail.pop(0)

        for i, (tx, ty) in enumerate(trail[:-1]):
            alpha = i / len(trail)
            c = tuple(int(v * alpha * 0.4) for v in DOT_ACTIVE)
            if len(c) == 3:
                pygame.draw.circle(screen, c, (tx, ty), 3)

        # Head dot
        dot_color = DOT_ACTIVE if active else DOT_IDLE
        radius = 18 if active else 10
        pygame.draw.circle(screen, dot_color, (dot_x, dot_y), radius)
        pygame.draw.circle(screen, (255, 255, 255), (dot_x, dot_y), radius, 2)

        # Crosshair lines
        pygame.draw.line(screen, (*dot_color, 80), (panel_x, dot_y), (dot_x, dot_y), 1)
        pygame.draw.line(screen, (*dot_color, 80), (dot_x, panel_y), (dot_x, dot_y), 1)

        # Axis labels
        lbl = font_small.render("← LEFT / RIGHT →", True, LABEL_COLOR)
        screen.blit(lbl, (panel_x - lbl.get_width()//2, PAD + 60 + panel_h + 6))
        lbl2 = font_small.render("↑ UP / DOWN ↓", True, LABEL_COLOR)
        lbl2 = pygame.transform.rotate(lbl2, 90)
        screen.blit(lbl2, (PAD - lbl2.get_width() - 4, panel_y - lbl2.get_height()//2))

        # ── Right panel: position readout ─────────────────────────────────────
        rx = PAD + panel_w + PAD * 2
        ry = PAD + 60
        rw = SW - rx - PAD

        status_color = DOT_ACTIVE if active else DOT_IDLE
        status_text  = "TRACKING" if active else "NO FACE"
        s = font_med.render(status_text, True, status_color)
        screen.blit(s, (rx + (rw - s.get_width()) // 2, ry))

        def val_row(label, value, unit, ypos):
            lbl = font_small.render(label, True, LABEL_COLOR)
            screen.blit(lbl, (rx, ypos))
            num = font_large.render(f"{value:+.3f}", True, ACCENT)
            screen.blit(num, (rx, ypos + 26))
            u = font_small.render(unit, True, LABEL_COLOR)
            screen.blit(u, (rx + num.get_width() + 6, ypos + 26 + num.get_height() - u.get_height()))
            return ypos + 26 + num.get_height() + 20

        cy_pos = ry + 60
        cy_pos = val_row("X  (left / right)", x, "m", cy_pos)
        cy_pos = val_row("Y  (up / down)",    y, "m", cy_pos)
        cy_pos = val_row("Z  (distance)",      z, "m", cy_pos)

        pygame.display.flip()
        clock.tick(60)


if __name__ == "__main__":
    main()
