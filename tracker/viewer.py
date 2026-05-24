"""
Primary viewer selection with hysteresis.

Rules (in priority order):
  1. Faces with |yaw| > GAZE_THRESHOLD are excluded (not looking at screen).
  2. Among remaining faces, rank by depth (closest = primary).
  3. A new candidate must hold top rank for HYSTERESIS_FRAMES before
     displacing the current primary. This prevents thrashing when two
     people stand equidistant.

Output: a smoothed 3D eye position in screen-relative coordinates (meters).
  Origin = screen center.
  +X = right, +Y = up, +Z = viewer direction (toward camera).
"""

from __future__ import annotations
import math
from dataclasses import dataclass
from typing import Optional

import numpy as np

from .detector import DetectedFace


@dataclass
class ViewerState:
    # Smoothed eye position relative to screen center, in meters
    eye_x: float = 0.0
    eye_y: float = 0.0
    eye_z: float = 1.8
    # Whether a live viewer is being tracked
    active: bool = False


class PrimaryViewerSelector:
    def __init__(
        self,
        camera_hfov_deg: float,
        frame_w: int,
        frame_h: int,
        cam_offset_x: float,
        cam_offset_y: float,
        cam_offset_z: float,
        gaze_threshold_rad: float,
        hysteresis_frames: int,
        lerp_xy: float,
        lerp_z: float,
        default_z: float,
    ):
        self._focal_px = (frame_w / 2) / math.tan(math.radians(camera_hfov_deg) / 2)
        self._frame_w = frame_w
        self._frame_h = frame_h
        self._cam_off = (cam_offset_x, cam_offset_y, cam_offset_z)
        self._gaze_thresh = gaze_threshold_rad
        self._hysteresis = hysteresis_frames
        self._lerp_xy = lerp_xy
        self._lerp_z  = lerp_z

        self._current_primary_id: Optional[int] = None
        self._candidate_id: Optional[int] = None
        self._candidate_count: int = 0

        # Smoothed state
        self._state = ViewerState(eye_z=default_z)

    def update(self, faces: list[DetectedFace]) -> ViewerState:
        eligible = [f for f in faces if abs(f.yaw) < self._gaze_thresh]

        if not eligible:
            self._current_primary_id = None
            self._candidate_id = None
            self._candidate_count = 0
            self._state.active = False
            return self._state

        # Sort by distance (closest first)
        eligible.sort(key=lambda f: f.depth_m)
        closest = eligible[0]

        # Hysteresis: candidate must win for N frames before promotion
        if closest.face_id == self._current_primary_id:
            self._candidate_id = None
            self._candidate_count = 0
        else:
            if closest.face_id == self._candidate_id:
                self._candidate_count += 1
            else:
                self._candidate_id = closest.face_id
                self._candidate_count = 1

            if self._candidate_count >= self._hysteresis:
                self._current_primary_id = self._candidate_id
                self._candidate_id = None
                self._candidate_count = 0

        # Find the face that is currently primary (may not be the closest
        # if hysteresis hasn't elapsed yet)
        primary = next(
            (f for f in eligible if f.face_id == self._current_primary_id),
            closest,  # fallback: use closest if no primary locked yet
        )

        target_x, target_y, target_z = self._face_to_screen_coords(primary)

        # Lerp toward target
        a_xy = self._lerp_xy
        a_z  = self._lerp_z
        self._state.eye_x += (target_x - self._state.eye_x) * a_xy
        self._state.eye_y += (target_y - self._state.eye_y) * a_xy
        self._state.eye_z += (target_z - self._state.eye_z) * a_z
        self._state.active = True

        return self._state

    def _face_to_screen_coords(self, face: DetectedFace):
        """
        Convert normalized camera-frame face position to meters in
        screen-relative world space (origin = screen center).
        """
        # Camera-space position: NDC center coords → real-world angle
        cx_ndc = face.center_x - 0.5   # -0.5..0.5
        cy_ndc = -(face.center_y - 0.5)  # flip Y: up is positive

        dist = face.depth_m

        # Real-world X/Y at the plane of the face (camera-relative)
        cam_x = cx_ndc * 2 * dist * math.tan(math.radians(60) / 2)
        cam_y = cy_ndc * 2 * dist * math.tan(math.radians(60) / 2) * (self._frame_h / self._frame_w)

        # Shift from camera origin to screen-center origin
        screen_x = cam_x + self._cam_off[0]
        screen_y = cam_y + self._cam_off[1]
        screen_z = dist  + self._cam_off[2]

        # Clamp Z to avoid degenerate frustum
        screen_z = max(0.3, screen_z)

        return screen_x, screen_y, screen_z
