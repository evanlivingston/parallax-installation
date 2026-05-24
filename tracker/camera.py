"""
Camera abstraction: Intel RealSense D4xx or plain webcam.

Both return (color_bgr: np.ndarray, depth_frame_or_None).
For the webcam path, depth_frame is None and depth must be estimated
from face bounding-box size in detector.py.
"""

import numpy as np
import cv2


class WebcamCamera:
    def __init__(self, index: int, width: int, height: int):
        self._cap = cv2.VideoCapture(index)
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self._cap.set(cv2.CAP_PROP_FPS, 30)
        # Disable autofocus / auto-exposure for consistent tracking
        self._cap.set(cv2.CAP_PROP_AUTOFOCUS, 0)

    def read(self):
        ok, frame = self._cap.read()
        if not ok:
            return None, None
        return frame, None   # (color_bgr, depth=None)

    def close(self):
        self._cap.release()


class RealSenseCamera:
    def __init__(self, width: int, height: int):
        import pyrealsense2 as rs  # optional dependency

        self._pipeline = rs.pipeline()
        cfg = rs.config()
        cfg.enable_stream(rs.stream.color, width, height, rs.format.bgr8, 30)
        cfg.enable_stream(rs.stream.depth, width, height, rs.format.z16, 30)
        profile = self._pipeline.start(cfg)

        # Align depth to color frame
        align_to = rs.stream.color
        self._align = rs.align(align_to)

        # Cache depth scale (meters per unit)
        depth_sensor = profile.get_device().first_depth_sensor()
        self._depth_scale = depth_sensor.get_depth_scale()

    def read(self):
        frames = self._pipeline.wait_for_frames()
        aligned = self._align.process(frames)
        color = np.asarray(aligned.get_color_frame().get_data())
        depth = np.asarray(aligned.get_depth_frame().get_data()).astype(np.float32)
        depth *= self._depth_scale   # convert to meters
        return color, depth

    def close(self):
        self._pipeline.stop()


def make_camera(mode: str, index: int, width: int, height: int):
    if mode == "realsense":
        return RealSenseCamera(width, height)
    return WebcamCamera(index, width, height)
