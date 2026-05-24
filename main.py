"""
Gallery head-tracking parallax installation.

Architecture
------------
  Main thread  : 60fps render loop (moderngl + pygame)
  Worker thread: camera read + face detection (MediaPipe, ~20-30fps)
  Shared state : tracker.viewer.PrimaryViewerSelector (thread-safe via lock)

Usage
-----
  python main.py [--fullscreen] [--realsense] [--debug]

Press ESC or Q to quit.
Press D to toggle debug overlay.
Press R to reset smoothed eye position.
"""

import argparse
import sys
import time
import threading

import pygame
import moderngl
import numpy as np

import config
from tracker.camera   import make_camera
from tracker.detector import FaceDetector, AsyncDetector
from tracker.viewer   import PrimaryViewerSelector, ViewerState
from renderer.frustum import off_axis_projection, view_translation
from renderer.scene   import Scene


# ── Debug overlay ────────────────────────────────────────────────────────────

class DebugOverlay:
    def __init__(self, screen: pygame.Surface):
        self._screen = screen
        self._font = pygame.font.SysFont("monospace", 18)

    def draw(self, state: ViewerState, fps: float, face_count: int, zoom_z: float):
        lines = [
            f"FPS: {fps:5.1f}",
            f"Eye  X: {state.eye_x:+.3f} m",
            f"Eye  Y: {state.eye_y:+.3f} m",
            f"Zoom Z: {zoom_z:+.2f} m  (+/- to adjust)",
            f"Active: {state.active}",
            f"Faces: {face_count}",
        ]
        y = 10
        for line in lines:
            surf = self._font.render(line, True, (200, 255, 100))
            self._screen.blit(surf, (10, y))
            y += 22


# ── Worker ───────────────────────────────────────────────────────────────────

class TrackingWorker:
    """
    Reads camera frames and updates viewer state in a background thread.
    The main render loop reads self.state on every frame.
    """

    def __init__(self, selector: PrimaryViewerSelector, async_det: AsyncDetector):
        self._selector  = selector
        self._async_det = async_det
        self._state     = ViewerState(eye_z=config.DEFAULT_EYE_Z)
        self._lock      = threading.Lock()
        self._cam       = make_camera(
            config.CAMERA_MODE,
            config.WEBCAM_INDEX,
            config.CAPTURE_W,
            config.CAPTURE_H,
        )
        self._running   = True
        self._thread    = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    @property
    def state(self) -> ViewerState:
        with self._lock:
            return ViewerState(
                eye_x=self._state.eye_x,
                eye_y=self._state.eye_y,
                eye_z=self._state.eye_z,
                active=self._state.active,
            )

    @property
    def face_count(self) -> int:
        return len(self._async_det.result)

    def _loop(self):
        while self._running:
            frame, depth = self._cam.read()
            if frame is None:
                time.sleep(0.01)
                continue

            self._async_det.push(frame, depth)
            faces = self._async_det.result
            new_state = self._selector.update(faces)

            with self._lock:
                self._state = new_state

    def stop(self):
        self._running = False
        self._thread.join(timeout=2)
        self._cam.close()
        self._async_det.close()


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fullscreen", action="store_true",
                        help="Run fullscreen (for installation)")
    parser.add_argument("--realsense", action="store_true",
                        help="Use Intel RealSense depth camera")
    parser.add_argument("--debug", action="store_true",
                        help="Show debug overlay on startup")
    args = parser.parse_args()

    if args.realsense:
        config.CAMERA_MODE = "realsense"
    if args.fullscreen:
        config.FULLSCREEN = True

    # ── Pygame / OpenGL window setup ─────────────────────────────────────────
    pygame.init()

    # Must be set before set_mode on macOS to get a Core Profile 3.3 context
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK,
                                    pygame.GL_CONTEXT_PROFILE_CORE)
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_FORWARD_COMPATIBLE_FLAG, 1)

    flags = pygame.OPENGL | pygame.DOUBLEBUF
    if config.FULLSCREEN:
        flags |= pygame.FULLSCREEN
    pygame.display.set_mode((config.DISPLAY_W, config.DISPLAY_H), flags)
    pygame.display.set_caption("Head Tracking Parallax")

    ctx = moderngl.create_context(require=330)
    ctx.enable(moderngl.DEPTH_TEST)
    ctx.enable(moderngl.CULL_FACE)

    # Pygame surface for 2D overlay (blitted via texture each frame)
    overlay_surf = pygame.Surface(
        (config.DISPLAY_W, config.DISPLAY_H), pygame.SRCALPHA
    )

    # ── Build tracker objects ─────────────────────────────────────────────────
    detector = FaceDetector(
        max_faces=8,
        min_confidence=config.FACE_CONFIDENCE,
        camera_hfov_deg=config.CAMERA_HFOV_DEG,
        frame_w=config.CAPTURE_W,
    )
    async_det = AsyncDetector(detector)

    selector = PrimaryViewerSelector(
        camera_hfov_deg=config.CAMERA_HFOV_DEG,
        frame_w=config.CAPTURE_W,
        frame_h=config.CAPTURE_H,
        cam_offset_x=config.CAMERA_TO_SCREEN_X_OFFSET,
        cam_offset_y=config.CAMERA_TO_SCREEN_Y_OFFSET,
        cam_offset_z=config.CAMERA_TO_SCREEN_Z_OFFSET,
        gaze_threshold_rad=config.GAZE_THRESHOLD_RAD,
        hysteresis_frames=config.HYSTERESIS_FRAMES,
        lerp_xy=config.POSITION_LERP_XY,
        lerp_z=config.POSITION_LERP_Z,
        default_z=config.DEFAULT_EYE_Z,
    )

    worker = TrackingWorker(selector, async_det)

    # ── Build scene ───────────────────────────────────────────────────────────
    scene = Scene(ctx)

    # ── Overlay (debug HUD) ───────────────────────────────────────────────────
    pygame.font.init()
    overlay = DebugOverlay(overlay_surf)

    # Overlay texture (updated each frame when debug is on)
    overlay_tex = ctx.texture((config.DISPLAY_W, config.DISPLAY_H), 4)
    overlay_tex.filter = moderngl.LINEAR, moderngl.LINEAR

    # Simple full-screen quad prog for overlay
    quad_prog = ctx.program(
        vertex_shader="""
            #version 330
            in vec2 in_vert;
            in vec2 in_uv;
            out vec2 v_uv;
            void main() { gl_Position = vec4(in_vert, 0.0, 1.0); v_uv = in_uv; }
        """,
        fragment_shader="""
            #version 330
            uniform sampler2D tex;
            in vec2 v_uv;
            out vec4 f_color;
            void main() { f_color = texture(tex, v_uv); }
        """,
    )
    quad_prog["tex"].value = 0
    quad_vbo = ctx.buffer(np.array([
        -1,-1, 0,1,  1,-1, 1,1,  1,1, 1,0,
        -1,-1, 0,1,  1,1,  1,0, -1,1, 0,0,
    ], dtype=np.float32).tobytes())
    quad_vao = ctx.vertex_array(quad_prog, [(quad_vbo, "2f 2f", "in_vert", "in_uv")])

    # ── Main loop ─────────────────────────────────────────────────────────────
    clock      = pygame.time.Clock()
    show_debug = args.debug
    zoom_z     = config.DEFAULT_EYE_Z   # live-adjustable baseline Z
    t_start    = time.perf_counter()
    fps_acc    = 0.0
    fps_frames = 0
    fps_display = 0.0

    try:
        while True:
            # Events
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    raise SystemExit
                if event.type == pygame.KEYDOWN:
                    if event.key in (pygame.K_ESCAPE, pygame.K_q):
                        raise SystemExit
                    if event.key == pygame.K_d:
                        show_debug = not show_debug
                    if event.key == pygame.K_r:
                        zoom_z = config.DEFAULT_EYE_Z
                    if event.key in (pygame.K_EQUALS, pygame.K_PLUS):
                        zoom_z = min(zoom_z + 0.25, 12.0)
                    if event.key == pygame.K_MINUS:
                        zoom_z = max(zoom_z - 0.25, 0.5)
                    if event.key == pygame.K_l:
                        scene.reload()

            t = time.perf_counter() - t_start

            # Get latest viewer state (never blocks)
            vs = worker.state

            # Z comes from zoom_z (manual control); X/Y come from face tracking.
            # IPD-based depth estimation is too noisy to use for Z directly.
            eye_x = vs.eye_x
            eye_y = vs.eye_y
            eye_z = zoom_z

            # Build matrices
            proj = off_axis_projection(
                eye_x, eye_y, eye_z,
                config.SCREEN_WIDTH_M, config.SCREEN_HEIGHT_M,
                config.NEAR, config.FAR,
            )
            view = view_translation(eye_x, eye_y, eye_z)

            # Render 3D scene
            bg = scene.background
            ctx.clear(bg[0], bg[1], bg[2])
            scene.render(proj, view, (eye_x, eye_y, eye_z), t)

            # Debug overlay - needs alpha blending so transparent pixels don't wipe the 3D scene
            if show_debug:
                overlay_surf.fill((0, 0, 0, 0))
                overlay.draw(vs, fps_display, worker.face_count, zoom_z)
                raw = pygame.image.tostring(overlay_surf, "RGBA", True)
                overlay_tex.write(raw)
                ctx.disable(moderngl.DEPTH_TEST)
                ctx.enable(moderngl.BLEND)
                ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
                overlay_tex.use(0)
                quad_vao.render(moderngl.TRIANGLES)
                ctx.disable(moderngl.BLEND)
                ctx.enable(moderngl.DEPTH_TEST)

            pygame.display.flip()

            dt = clock.tick(60) / 1000.0
            fps_acc    += 1.0 / max(dt, 1e-6)
            fps_frames += 1
            if fps_frames >= 30:
                fps_display = fps_acc / fps_frames
                fps_acc = fps_frames = 0

    except (SystemExit, KeyboardInterrupt):
        pass
    finally:
        worker.stop()
        pygame.quit()


if __name__ == "__main__":
    main()
