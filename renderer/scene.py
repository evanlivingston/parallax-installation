"""
Loads the scene from scene.yaml and builds moderngl VAOs.
Call scene.reload() (or press L) to pick up edits without restarting.
"""

from __future__ import annotations
import math
import os
from pathlib import Path
from typing import Optional

import numpy as np
import moderngl
import yaml

from .glb_mesh import load_glb

_SHADER_DIR  = Path(__file__).parent / "shaders"
_SCENE_YAML  = Path(__file__).parent.parent / "scene.yaml"

# Cache loaded GLB geometry so repeated references to the same file are free
_glb_cache: dict[str, tuple] = {}


def _load_shader(ctx):
    vert = (_SHADER_DIR / "vert.glsl").read_text()
    frag = (_SHADER_DIR / "frag.glsl").read_text()
    return ctx.program(vertex_shader=vert, fragment_shader=frag)


def _cube_mesh():
    v = np.array([
        [-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],
        [-1,-1, 1],[1,-1, 1],[1,1, 1],[-1,1, 1],
    ], dtype=np.float32)
    faces = [
        ([4,5,6,7], [ 0, 0, 1]),
        ([1,0,3,2], [ 0, 0,-1]),
        ([0,4,7,3], [-1, 0, 0]),
        ([5,1,2,6], [ 1, 0, 0]),
        ([7,6,2,3], [ 0, 1, 0]),
        ([0,1,5,4], [ 0,-1, 0]),
    ]
    verts, norms = [], []
    for (a,b,c,d), n in faces:
        for tri in [(a,b,c),(a,c,d)]:
            for idx in tri:
                verts.append(v[idx])
                norms.append(n)
    return np.array(verts, np.float32), np.array(norms, np.float32)


_CUBE_V, _CUBE_N = _cube_mesh()


def _resolve_path(p: str) -> str:
    return str(Path(p).expanduser().resolve())


def _get_glb(path: str):
    resolved = _resolve_path(path)
    if resolved not in _glb_cache:
        _glb_cache[resolved] = load_glb(resolved)
    return _glb_cache[resolved]


def _make_vao(ctx, prog, verts, norms, color):
    colors = np.tile(color, (len(verts), 1)).astype(np.float32)
    data = np.hstack([verts, norms, colors])
    vao = ctx.vertex_array(
        prog,
        [(ctx.buffer(data.tobytes()), "3f 3f 3f",
          "in_position", "in_normal", "in_color")],
    )
    return vao, len(verts)


class _Obj:
    def __init__(self, vao, n_verts, position, scale, spin_axis, spin_speed):
        self.vao        = vao
        self.n          = n_verts
        self.pos        = np.array(position, np.float32)
        self.scale      = float(scale)
        ax              = np.array(spin_axis, np.float32)
        self.spin_axis  = ax / (np.linalg.norm(ax) + 1e-9)
        self.spin_speed = float(spin_speed)

    def model_matrix(self, t: float) -> np.ndarray:
        angle = t * self.spin_speed
        c, s = math.cos(angle), math.sin(angle)
        ax, ay, az = self.spin_axis
        rot = np.array([
            [c+ax*ax*(1-c),    ax*ay*(1-c)-az*s, ax*az*(1-c)+ay*s, 0],
            [ay*ax*(1-c)+az*s, c+ay*ay*(1-c),    ay*az*(1-c)-ax*s, 0],
            [az*ax*(1-c)-ay*s, az*ay*(1-c)+ax*s, c+az*az*(1-c),    0],
            [0, 0, 0, 1],
        ], np.float32)
        sc = np.diag([self.scale]*3 + [1.0]).astype(np.float32)
        tr = np.eye(4, dtype=np.float32)
        tr[:3, 3] = self.pos
        return tr @ rot @ sc


class Scene:
    def __init__(self, ctx: moderngl.Context):
        self._ctx     = ctx
        self._prog    = _load_shader(ctx)
        self._objects: list[_Obj] = []
        self._bg      = (0.02, 0.02, 0.04)
        self._yaml_mtime: float = 0.0
        self.reload()

    def reload(self):
        """Parse scene.yaml and rebuild all VAOs. Safe to call at any time."""
        try:
            mtime = _SCENE_YAML.stat().st_mtime
            data  = yaml.safe_load(_SCENE_YAML.read_text())
        except Exception as e:
            print(f"[scene] reload failed: {e}")
            return

        bg = data.get("background", [0.02, 0.02, 0.04])
        self._bg = tuple(float(x) for x in bg)

        new_objects = []
        for spec in data.get("objects", []):
            obj = self._build_object(spec)
            if obj is not None:
                new_objects.append(obj)

        # Release old VAOs before replacing
        for old in self._objects:
            old.vao.release()

        self._objects    = new_objects
        self._yaml_mtime = mtime
        print(f"[scene] loaded {len(self._objects)} objects from scene.yaml")

    def _build_object(self, spec: dict) -> Optional[_Obj]:
        name     = spec.get("name", "?")
        kind     = spec.get("type", "cube")
        position = spec.get("position", [0, 0, 0])
        scale    = spec.get("scale", 1.0)
        color    = spec.get("color", [0.8, 0.8, 0.8])
        spin_ax  = spec.get("spin_axis",  [0, 1, 0])
        spin_spd = spec.get("spin_speed", 0.0)

        try:
            if kind == "glb":
                path = spec.get("path", "")
                v, n, height_m, _ = _get_glb(path)
                # If scene.yaml gives an explicit scale use it directly.
                # If scale looks like it was meant as a world-height override
                # (unlikely with the current format), use as-is.
                vao, nv = _make_vao(self._ctx, self._prog, v, n, color)
            elif kind == "cube":
                vao, nv = _make_vao(self._ctx, self._prog, _CUBE_V, _CUBE_N, color)
            else:
                print(f"[scene] unknown type '{kind}' for object '{name}', skipping")
                return None
        except Exception as e:
            print(f"[scene] failed to build '{name}': {e}")
            return None

        return _Obj(vao, nv, position, scale, spin_ax, spin_spd)

    @property
    def background(self):
        return self._bg

    def render(self, proj: np.ndarray, view: np.ndarray, eye: tuple, t: float):
        self._prog["proj"].write(proj.T.tobytes())
        self._prog["view"].write(view.T.tobytes())
        self._prog["eye_pos"].value = tuple(eye)

        for obj in self._objects:
            m = obj.model_matrix(t)
            self._prog["model"].write(m.T.tobytes())
            obj.vao.render(moderngl.TRIANGLES)
