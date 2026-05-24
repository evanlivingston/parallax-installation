"""
Gallery installation configuration.
Tune these values for your specific screen and space.
"""

# ── Screen physical dimensions (meters) ─────────────────────────────────────
# Measure your actual display panel (not bezel-to-bezel, just the active area)
SCREEN_WIDTH_M  = 0.698   # 31" 16:9 active panel width
SCREEN_HEIGHT_M = 0.393   # 31" 16:9 active panel height

# ── Clipping planes ─────────────────────────────────────────────────────────
NEAR = 0.05
FAR  = 50.0

# ── Camera capture ──────────────────────────────────────────────────────────
# Set to "realsense" if an Intel RealSense D4xx is connected, else "webcam"
CAMERA_MODE  = "webcam"
WEBCAM_INDEX = 0
CAPTURE_W    = 640
CAPTURE_H    = 480

# Horizontal field-of-view of the camera lens (degrees).
# 70 is typical for a standard webcam; RealSense RGB is ~69.
CAMERA_HFOV_DEG = 70.0

# Physical distance from camera optical center to screen center (meters).
# Measure where you mount the camera relative to the TV.
CAMERA_TO_SCREEN_X_OFFSET = 0.0   # horizontal: 0 = camera centered above/below
CAMERA_TO_SCREEN_Y_OFFSET = -0.05  # vertical: camera is 5cm above screen center
CAMERA_TO_SCREEN_Z_OFFSET = 0.0   # depth: camera flush with screen plane

# ── Viewer tracking ─────────────────────────────────────────────────────────
# Frames a new candidate must hold "closest" status before becoming primary.
HYSTERESIS_FRAMES = 20

# Yaw/pitch threshold (radians) outside which a face is considered "not looking"
# at the screen and excluded from primary candidacy.
GAZE_THRESHOLD_RAD = 0.6  # ~34 degrees

# Min MediaPipe detection confidence
FACE_CONFIDENCE = 0.5

# ── Rendering ───────────────────────────────────────────────────────────────
DISPLAY_W = 1920
DISPLAY_H = 1080
FULLSCREEN = False   # set True for the actual installation

# Default eye position used before any tracking data arrives.
DEFAULT_EYE_X =  0.0
DEFAULT_EYE_Y =  0.0
DEFAULT_EYE_Z =  1.8   # viewer ~1.8m from screen

# Lerp factor applied each frame to smooth head position [0..1].
# Lower = smoother but more lag at high head velocity.
POSITION_LERP_XY = 0.4
POSITION_LERP_Z  = 0.2
