# Off-Axis Parallax Installation

Head-tracking parallax display for gallery installation. A webcam tracks the viewer's head position and drives an asymmetric (off-axis) frustum projection in Godot, creating the illusion that the virtual object is physically present behind the screen.

## How it works

The screen acts as a window into a virtual space. As the viewer moves their head, the camera frustum shifts to match their viewing angle - objects behind the screen plane exhibit correct parallax depth cues without glasses or special hardware.

**Key principle:** objects placed at world Z=0 (the screen plane) appear perfectly anchored. Objects behind (negative Z) have depth parallax. The viewer's physical distance from the screen should match the camera node's Z position in Godot.

---

## Requirements

- Python 3.10+
- [uv](https://github.com/astral-sh/uv) (Python package manager)
- [Godot 4.6](https://godotengine.org)
- Webcam (or Intel RealSense D435 for depth tracking)

---

## Setup

### 1. Python tracker

```bash
cd tracking
uv venv --python 3.10
source .venv/bin/activate
uv pip install -r requirements.txt
```

Download the MediaPipe face landmark model:

```bash
curl -L "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task" -o face_landmarker.task
```

### 2. Godot scene

Open Godot 4.6, then **File > Open Project** and select the `godot/` folder.

The scene will auto-import assets on first open.

---

## Running

### Start the tracker (Terminal 1)

```bash
cd tracking
source .venv/bin/activate
python headless.py
```

With an Intel RealSense depth camera:

```bash
python headless.py --realsense
```

Send to a remote machine (e.g. a gallery PC running Godot):

```bash
python headless.py --host 192.168.1.50 --port 9876
```

### Start the visual monitor (Terminal 2, optional)

```bash
python monitor.py
```

Shows a live window with the tracked head position as a moving dot, plus X/Y/Z readouts. Useful for calibration.

### Run the Godot scene

Hit **F5** in the Godot editor, or export and run the binary. Godot listens on UDP port 9876 for tracker packets.

---

## Calibration

All calibration is done via the **Camera3D** node's Inspector in Godot:

| Parameter | What it does |
|-----------|-------------|
| `screen_size_inches` | Diagonal size of your physical display panel (the active area, not bezel) |
| `screen_aspect` | Aspect ratio - leave at `1.778` for 16:9 |
| `tracking_scale` | Scales head movement. `1.0` is physically correct and most convincing |
| `flip_x` | Toggle if parallax feels backwards (webcams typically mirror) |
| `editor_preview_offset` | Simulate head position in editor without running tracker |

**Camera placement:** position the Camera3D node in the Godot editor at the expected viewer location. Its Z distance from the origin (screen plane = Z=0) must match the physical distance from viewer to display - typically 1.5-2.5m for a gallery installation.

**Object placement:** place the subject with its front face at world Z=0. Objects at Z=0 are perfectly anchored - no swim. Objects at negative Z have correct depth parallax.

**Python smoothing:** edit `POSITION_LERP_XY` in `config.py` to tune tracking responsiveness. The Godot `lerp_speed` should be set to `1.0` since Python already handles smoothing.

---

## Project structure

```
tracking/
  headless.py          - tracker: reads webcam, sends head position via UDP
  monitor.py           - visual debug monitor for the tracker
  config.py            - tracker configuration (smoothing, camera params)
  main.py              - standalone Python renderer (alternative to Godot)
  scene.yaml           - scene definition for the Python renderer
  tracker/
    camera.py          - webcam / RealSense abstraction
    detector.py        - MediaPipe face detection
    viewer.py          - primary viewer selection and smoothing
  renderer/            - Python/moderngl renderer (alternative to Godot)
  godot/
    scenes/main.tscn   - main Godot scene
    scenes/room.tscn   - gallery room geometry
    scripts/
      OffAxisCamera.gd - off-axis frustum camera (attach to Camera3D)
      SceneSetup.gd    - scene initialisation
    assets/            - GLB models
```

---

## UDP packet format

The tracker sends JSON over UDP at ~30fps:

```json
{"x": 0.05, "y": -0.02, "z": 1.8, "active": true}
```

- `x`, `y`, `z` - eye position in meters, screen-relative (origin = screen center, +Z toward viewer)
- `active` - whether a face is currently being tracked

Default ports: `9876` (Godot), `9877` (monitor).
