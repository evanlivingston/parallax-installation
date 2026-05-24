"""
Headless tracker: runs face detection and broadcasts eye position to Godot via UDP.

Usage:
    python headless.py
    python headless.py --host 192.168.1.5 --port 9876
    python headless.py --realsense

Packet: {"x": 0.05, "y": -0.02, "z": 1.8, "active": true}
"""

import argparse
import json
import socket
import time
import threading

from rich.console import Console
from rich.live    import Live
from rich.table   import Table
from rich.panel   import Panel
from rich.columns import Columns
from rich.text    import Text
import rich.box

import config
from tracker.camera   import make_camera
from tracker.detector import FaceDetector, AsyncDetector
from tracker.viewer   import PrimaryViewerSelector, ViewerState


# ── Shared stats updated by the main loop ────────────────────────────────────

class Stats:
    def __init__(self):
        self.state      = ViewerState()
        self.faces      = 0
        self.fps        = 0.0
        self.packets    = 0
        self.dest       = ""
        self._lock      = threading.Lock()

    def update(self, state, faces, fps, packets):
        with self._lock:
            self.state   = state
            self.faces   = faces
            self.fps     = fps
            self.packets = packets

    def snapshot(self):
        with self._lock:
            return (self.state, self.faces, self.fps, self.packets)


def build_display(stats: Stats) -> Panel:
    state, faces, fps, packets = stats.snapshot()

    # Eye position panel
    pos_table = Table(box=rich.box.SIMPLE, show_header=False, padding=(0,1))
    pos_table.add_column(style="dim")
    pos_table.add_column(justify="right", style="bold cyan")
    pos_table.add_row("X (left/right)", f"{state.eye_x:+.3f} m")
    pos_table.add_row("Y (up/down)",    f"{state.eye_y:+.3f} m")
    pos_table.add_row("Z (distance)",   f"{state.eye_z:+.3f} m")

    # Status panel
    tracking_color = "green" if state.active else "red"
    tracking_text  = "TRACKING" if state.active else "NO FACE"

    stat_table = Table(box=rich.box.SIMPLE, show_header=False, padding=(0,1))
    stat_table.add_column(style="dim")
    stat_table.add_column(justify="right")
    stat_table.add_row("Status",  Text(tracking_text, style=f"bold {tracking_color}"))
    stat_table.add_row("Faces",   f"{faces}")
    stat_table.add_row("FPS",     f"{fps:.0f}")
    stat_table.add_row("Packets", f"{packets}")
    stat_table.add_row("Target",  Text(stats.dest, style="dim"))

    cols = Columns([
        Panel(pos_table,  title="Eye Position",  border_style="cyan"),
        Panel(stat_table, title="Status",        border_style="green" if state.active else "red"),
    ])

    return Panel(cols, title="[bold]Head Tracking[/bold]", border_style="bright_black")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9876)
    parser.add_argument("--monitor-port", type=int, default=9877)
    parser.add_argument("--realsense", action="store_true")
    args = parser.parse_args()

    if args.realsense:
        config.CAMERA_MODE = "realsense"

    cam     = make_camera(config.CAMERA_MODE, config.WEBCAM_INDEX,
                          config.CAPTURE_W, config.CAPTURE_H)
    det     = FaceDetector(camera_hfov_deg=config.CAMERA_HFOV_DEG,
                           frame_w=config.CAPTURE_W, frame_h=config.CAPTURE_H)
    async_d = AsyncDetector(det)

    selector = PrimaryViewerSelector(
        camera_hfov_deg=config.CAMERA_HFOV_DEG,
        frame_w=config.CAPTURE_W, frame_h=config.CAPTURE_H,
        cam_offset_x=config.CAMERA_TO_SCREEN_X_OFFSET,
        cam_offset_y=config.CAMERA_TO_SCREEN_Y_OFFSET,
        cam_offset_z=config.CAMERA_TO_SCREEN_Z_OFFSET,
        gaze_threshold_rad=config.GAZE_THRESHOLD_RAD,
        hysteresis_frames=config.HYSTERESIS_FRAMES,
        lerp_xy=config.POSITION_LERP_XY,
        lerp_z=config.POSITION_LERP_Z,
        default_z=config.DEFAULT_EYE_Z,
    )

    sock     = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    dest     = (args.host, args.port)
    monitor  = (args.host, args.monitor_port)
    stats    = Stats()
    stats.dest = f"{dest[0]}:{dest[1]}"

    # FPS tracking
    frame_times = []

    try:
        with Live(build_display(stats), refresh_per_second=10, console=Console()) as live:
            packets = 0
            while True:
                t0 = time.perf_counter()

                frame, depth = cam.read()
                if frame is None:
                    time.sleep(0.01)
                    continue

                async_d.push(frame, depth)
                state = selector.update(async_d.result)

                packet = json.dumps({
                    "x": round(state.eye_x, 4),
                    "y": round(state.eye_y, 4),
                    "z": round(state.eye_z, 4),
                    "active": state.active,
                }).encode()
                sock.sendto(packet, dest)
                sock.sendto(packet, monitor)
                packets += 1

                # FPS over last 30 frames
                frame_times.append(time.perf_counter())
                if len(frame_times) > 30:
                    frame_times.pop(0)
                fps = (len(frame_times) - 1) / max(frame_times[-1] - frame_times[0], 1e-6) if len(frame_times) > 1 else 0

                stats.update(state, len(async_d.result), fps, packets)
                live.update(build_display(stats))

    except KeyboardInterrupt:
        pass
    finally:
        cam.close()
        async_d.close()
        sock.close()


if __name__ == "__main__":
    main()
