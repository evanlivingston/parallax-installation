"""
Face detection and 3D head-position estimation.
Uses MediaPipe Tasks API (0.10+) with FaceLandmarker in VIDEO mode.

Returns a list of DetectedFace objects per frame, each with:
  - center_x/y  : normalized [0..1] coordinates in camera frame
  - bbox_w/h    : normalized bounding box dimensions
  - yaw/pitch   : face orientation in radians
  - depth_m     : estimated distance from camera in meters
"""

from __future__ import annotations
import math
import os
import threading
import queue
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
import cv2
import mediapipe as mp
from mediapipe.tasks.python import vision as mp_vision
from mediapipe.tasks.python.core import base_options as mp_base

_LEFT_EYE_INNER  = 133
_RIGHT_EYE_INNER = 362
_NOSE_TIP        = 1

_IPD_M = 0.063  # average inter-pupillary distance in meters

_MODEL_PATH = Path(__file__).parent.parent / "face_landmarker.task"


@dataclass
class DetectedFace:
    face_id: int
    center_x: float      # normalized 0..1 in camera frame
    center_y: float
    bbox_w: float        # normalized
    bbox_h: float
    yaw: float           # radians; positive = face turned right
    pitch: float         # radians; positive = face tilted up
    depth_m: float       # distance from camera in meters


class FaceDetector:
    def __init__(self, max_faces: int = 8, min_confidence: float = 0.5,
                 camera_hfov_deg: float = 70.0, frame_w: int = 640,
                 frame_h: int = 480):
        options = mp_vision.FaceLandmarkerOptions(
            base_options=mp_base.BaseOptions(model_asset_path=str(_MODEL_PATH)),
            running_mode=mp_vision.RunningMode.VIDEO,
            num_faces=max_faces,
            min_face_detection_confidence=min_confidence,
            min_tracking_confidence=min_confidence,
            output_face_blendshapes=False,
            output_facial_transformation_matrixes=False,
        )
        self._landmarker = mp_vision.FaceLandmarker.create_from_options(options)
        self._camera_hfov = math.radians(camera_hfov_deg)
        self._focal_px = (frame_w / 2) / math.tan(self._camera_hfov / 2)
        self._frame_w = frame_w
        self._frame_h = frame_h
        self._next_id = 0
        self._ts_us = 0  # monotonic timestamp in milliseconds

    def detect(self, color_bgr: np.ndarray,
               depth_map: Optional[np.ndarray]) -> list[DetectedFace]:
        self._ts_us += 33  # ~30fps worth of ms
        rgb = cv2.cvtColor(color_bgr, cv2.COLOR_BGR2RGB)
        mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self._landmarker.detect_for_video(mp_img, self._ts_us)

        if not result.face_landmarks:
            return []

        h, w = color_bgr.shape[:2]
        faces: list[DetectedFace] = []

        for i, lm_set in enumerate(result.face_landmarks):
            l_eye = lm_set[_LEFT_EYE_INNER]
            r_eye = lm_set[_RIGHT_EYE_INNER]
            nose  = lm_set[_NOSE_TIP]

            cx = (l_eye.x + r_eye.x) / 2
            cy = (l_eye.y + r_eye.y) / 2

            xs = [p.x for p in lm_set]
            ys = [p.y for p in lm_set]
            bw = max(xs) - min(xs)
            bh = max(ys) - min(ys)

            # Depth estimation
            if depth_map is not None:
                px = int(cx * w)
                py = int(cy * h)
                r = 8
                patch = depth_map[
                    max(0, py - r):py + r,
                    max(0, px - r):px + r,
                ]
                valid = patch[patch > 0.1]
                depth_m = float(np.median(valid)) if len(valid) else 1.5
            else:
                depth_m = self._ipd_depth(l_eye, r_eye, w, h)

            # Yaw/pitch from geometry
            dx_eye = (r_eye.x - l_eye.x) * w
            dy_eye = (r_eye.y - l_eye.y) * h
            eye_dist_px = math.hypot(dx_eye, dy_eye)
            nose_dx = (nose.x - cx) * w
            nose_dy = (nose.y - cy) * h
            yaw   = math.atan2(nose_dx,  eye_dist_px + 1e-6)
            pitch = math.atan2(-nose_dy, eye_dist_px + 1e-6)

            faces.append(DetectedFace(
                face_id=self._next_id,
                center_x=cx,
                center_y=cy,
                bbox_w=bw,
                bbox_h=bh,
                yaw=yaw,
                pitch=pitch,
                depth_m=depth_m,
            ))
            self._next_id = (self._next_id + 1) % 100000

        return faces

    def _ipd_depth(self, l_eye, r_eye, w, h):
        ipd_px = math.hypot((r_eye.x - l_eye.x) * w,
                            (r_eye.y - l_eye.y) * h)
        if ipd_px > 1.0:
            return (_IPD_M * self._focal_px) / ipd_px
        return 1.5

    def close(self):
        self._landmarker.close()


class AsyncDetector:
    def __init__(self, detector: FaceDetector):
        self._detector = detector
        self._in_q: queue.Queue = queue.Queue(maxsize=2)
        self._result: list[DetectedFace] = []
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def push(self, frame: np.ndarray, depth: Optional[np.ndarray]):
        try:
            self._in_q.put_nowait((frame, depth))
        except queue.Full:
            pass

    @property
    def result(self) -> list[DetectedFace]:
        with self._lock:
            return list(self._result)

    def _run(self):
        while True:
            frame, depth = self._in_q.get()
            faces = self._detector.detect(frame, depth)
            with self._lock:
                self._result = faces

    def close(self):
        self._detector.close()
