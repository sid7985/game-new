/**
 * Canonical list of asset names supported by AI GameForge.
 * Must stay in sync with `backend/godot_generator/schema.py` (PRIMITIVE_TYPES + GLB_ASSETS).
 */
export const PRIMITIVES = ["cube", "sphere", "plane", "capsule", "cylinder"];
export const GLB_ASSETS = ["robot.glb", "coin.glb", "tree.glb", "barrel.glb", "crate.glb"];

export const PRIMITIVE_LABELS = {
  cube: "Cube",
  sphere: "Sphere",
  plane: "Plane",
  capsule: "Capsule",
  cylinder: "Cylinder",
};

export const GLB_LABELS = {
  "robot.glb": "Robot",
  "coin.glb": "Coin",
  "tree.glb": "Tree",
  "barrel.glb": "Barrel",
  "crate.glb": "Crate",
};

/**
 * A tiny visual fallback so the asset library card has a recognisable color
 * even before the model is loaded into the viewport.
 */
export const ASSET_TINTS = {
  cube: "#4FC3F7",
  sphere: "#FF7043",
  plane: "#A1887F",
  capsule: "#9CCC65",
  cylinder: "#BA68C8",
  "robot.glb": "#FFB300",
  "coin.glb": "#FFD54F",
  "tree.glb": "#66BB6A",
  "barrel.glb": "#8D6E63",
  "crate.glb": "#A1887F",
};

export const NODE_KINDS = [
  "MeshInstance3D",
  "CharacterBody3D",
  "StaticBody3D",
  "RigidBody3D",
  "Area3D",
  "Camera3D",
  "DirectionalLight3D",
  "OmniLight3D",
  "Node3D",
];
