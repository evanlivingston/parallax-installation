"""
Off-axis (asymmetric) projection matrix.

The screen is treated as a physical window into the virtual world.
We build a frustum whose near-plane exactly coincides with the screen surface,
and whose apex is at the viewer's eye position.

Coordinate convention: right-handed, Y-up, -Z into screen (OpenGL standard).
"""

import numpy as np


def off_axis_projection(
    eye_x: float,
    eye_y: float,
    eye_z: float,
    screen_w: float,
    screen_h: float,
    near: float,
    far: float,
) -> np.ndarray:
    """
    Returns a 4x4 column-major float32 projection matrix.

    Parameters
    ----------
    eye_x, eye_y : viewer offset from screen center (meters), +X right, +Y up
    eye_z        : viewer distance from screen plane (meters), always > 0
    screen_w/h   : physical screen dimensions (meters)
    near, far    : clipping plane distances (meters from eye)
    """
    W = screen_w / 2
    H = screen_h / 2

    # Frustum bounds at the near plane (glFrustum convention)
    l = near * (-W - eye_x) / eye_z
    r = near * ( W - eye_x) / eye_z
    b = near * (-H - eye_y) / eye_z
    t = near * ( H - eye_y) / eye_z

    # Symmetric frustum sanity: l < r and b < t
    if r <= l or t <= b:
        # Degenerate - eye is outside screen bounds, fall back to symmetric
        fov_y = 2 * np.arctan(H / eye_z)
        aspect = screen_w / screen_h
        return _symmetric_perspective(fov_y, aspect, near, far)

    proj = np.zeros((4, 4), dtype=np.float32)
    proj[0, 0] =  2 * near / (r - l)
    proj[2, 0] =  (r + l) / (r - l)
    proj[1, 1] =  2 * near / (t - b)
    proj[2, 1] =  (t + b) / (t - b)
    proj[2, 2] = -(far + near) / (far - near)
    proj[3, 2] = -1.0
    proj[2, 3] = -2.0 * far * near / (far - near)

    return proj


def _symmetric_perspective(fov_y: float, aspect: float,
                            near: float, far: float) -> np.ndarray:
    f = 1.0 / np.tan(fov_y / 2)
    proj = np.zeros((4, 4), dtype=np.float32)
    proj[0, 0] = f / aspect
    proj[1, 1] = f
    proj[2, 2] = -(far + near) / (far - near)
    proj[3, 2] = -1.0
    proj[2, 3] = -2.0 * far * near / (far - near)
    return proj


def view_translation(eye_x: float, eye_y: float, eye_z: float) -> np.ndarray:
    """
    View matrix: translate world so the origin is at the eye position.
    The virtual world origin sits at the centre of the screen.
    """
    m = np.eye(4, dtype=np.float32)
    m[0, 3] = -eye_x
    m[1, 3] = -eye_y
    m[2, 3] = -eye_z
    return m
