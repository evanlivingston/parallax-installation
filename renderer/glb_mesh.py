"""
Load a GLB/GLTF file and return flat triangle-list arrays ready for moderngl.
Merges all meshes in the scene. Returns vertices and normals in Y-up space.
"""

from __future__ import annotations
import numpy as np
import trimesh


def load_glb(path: str):
    """
    Returns (verts_flat, norms_flat, center, scale_to_unit).

    verts_flat / norms_flat : float32 (N, 3) where N = total_faces * 3
    center                  : 3-vec center of bounding box
    scale_to_unit           : uniform scale that fits the tallest extent to 1m
    """
    loaded = trimesh.load(path, force="scene")

    # Dump all geometry into a single mesh (applies node transforms)
    if hasattr(loaded, "dump"):
        merged = loaded.dump(concatenate=True)
    else:
        merged = loaded

    # Recompute smooth normals from merged geometry
    merged = trimesh.Trimesh(
        vertices=merged.vertices,
        faces=merged.faces,
        process=False,
    )
    merged.fix_normals()

    verts = merged.vertices.astype(np.float32)
    norms = merged.vertex_normals.astype(np.float32)
    faces = merged.faces

    # Expand indexed mesh to flat triangle list
    verts_flat = verts[faces].reshape(-1, 3)
    norms_flat = norms[faces].reshape(-1, 3)

    # Detect dominant "up" axis from bounding box and re-orient to Y-up
    lo, hi = verts_flat.min(axis=0), verts_flat.max(axis=0)
    extents = hi - lo
    up_axis = int(np.argmax(extents))   # tallest axis = the model's up direction

    if up_axis == 2:
        # Z-up → Y-up: rotate -90° around X  (new_y=old_z, new_z=-old_y)
        tmp = verts_flat[:, 1].copy()
        verts_flat[:, 1] = verts_flat[:, 2]
        verts_flat[:, 2] = -tmp

        tmp = norms_flat[:, 1].copy()
        norms_flat[:, 1] = norms_flat[:, 2]
        norms_flat[:, 2] = -tmp

    # Re-center so model base sits at Y=0, centered in XZ
    lo, hi = verts_flat.min(axis=0), verts_flat.max(axis=0)
    center_xz = np.array([(lo[0] + hi[0]) / 2, 0, (lo[2] + hi[2]) / 2], dtype=np.float32)
    verts_flat -= center_xz
    # Shift up so base is at Y=0
    verts_flat[:, 1] -= lo[1]

    lo, hi = verts_flat.min(axis=0), verts_flat.max(axis=0)
    extents = hi - lo
    scale_to_unit = 1.0 / float(extents.max())

    return verts_flat, norms_flat, float(extents.max()), scale_to_unit
