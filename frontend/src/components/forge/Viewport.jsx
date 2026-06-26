/* eslint-disable react/no-unknown-property */
import React, { Suspense, useMemo } from "react";
import { Canvas } from "@react-three/fiber";
import { OrbitControls, Grid, useGLTF } from "@react-three/drei";
import * as THREE from "three";

const degToRad = THREE.MathUtils.degToRad;

const toVec3 = (v, fallback = { x: 0, y: 0, z: 0 }) => {
  if (!v) return [fallback.x, fallback.y, fallback.z];
  return [Number(v.x) || 0, Number(v.y) || 0, Number(v.z) || 0];
};

const toEuler = (v) => {
  const a = toVec3(v);
  return [degToRad(a[0]), degToRad(a[1]), degToRad(a[2])];
};

const toScale = (v) => {
  if (!v) return [1, 1, 1];
  return [Number(v.x) || 1, Number(v.y) || 1, Number(v.z) || 1];
};

const PRIMITIVE_SHAPES = ["cube", "sphere", "plane", "capsule", "cylinder"];

const GLB_ASSETS = new Set([
  "robot.glb",
  "coin.glb",
  "tree.glb",
  "barrel.glb",
  "crate.glb",
]);

// Pre-warm the GLB cache so the first prompt feels instant.
GLB_ASSETS.forEach((name) => {
  useGLTF.preload(`/assets/${name}`);
});

/* ------------------------------------------------------------------ */
/*  GLB renderer — loads the real .glb from public/assets via drei.   */
/* ------------------------------------------------------------------ */

function GlbModel({ asset }) {
  const { scene } = useGLTF(`/assets/${asset}`);
  // Clone so multiple instances of the same model don't share a transform
  // (otherwise moving one moves them all).
  const cloned = useMemo(() => scene.clone(true), [scene]);
  return <primitive object={cloned} />;
}

/* ------------------------------------------------------------------ */
/*  Primitive mesh renderer                                           */
/* ------------------------------------------------------------------ */

function PrimitiveMesh({ asset, mat }) {
  if (!PRIMITIVE_SHAPES.includes(asset)) return null;

  const color = mat?.color || "#cccccc";
  const metalness = Math.min(Math.max(Number(mat?.metallic) || 0, 0), 1);
  const roughness = Math.min(Math.max(Number(mat?.roughness) || 0.7, 0), 1);
  const emission = mat?.emission || null;
  const material = (
    <meshStandardMaterial
      color={color}
      metalness={metalness}
      roughness={roughness}
      emissive={emission || "#000000"}
      emissiveIntensity={emission ? 0.6 : 0}
    />
  );

  if (asset === "cube") {
    return (
      <mesh castShadow receiveShadow>
        <boxGeometry args={[1, 1, 1]} />
        {material}
      </mesh>
    );
  }
  if (asset === "sphere") {
    return (
      <mesh castShadow receiveShadow>
        <sphereGeometry args={[0.5, 32, 16]} />
        {material}
      </mesh>
    );
  }
  if (asset === "plane") {
    return (
      <mesh rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <planeGeometry args={[10, 10]} />
        {material}
      </mesh>
    );
  }
  if (asset === "capsule") {
    return (
      <mesh castShadow receiveShadow>
        <capsuleGeometry args={[0.4, 1, 8, 16]} />
        {material}
      </mesh>
    );
  }
  if (asset === "cylinder") {
    return (
      <mesh castShadow receiveShadow>
        <cylinderGeometry args={[0.5, 0.5, 1, 24]} />
        {material}
      </mesh>
    );
  }
  return null;
}

/* ------------------------------------------------------------------ */
/*  Node renderer (no recursion — Babel-safe).                        */
/* ------------------------------------------------------------------ */

function NodeRender({ node }) {
  const kind = node.kind || "Node3D";
  const position = toVec3(node.position);

  if (kind === "DirectionalLight3D") {
    return (
      <directionalLight
        position={position}
        color={node.light_color || "#ffffff"}
        intensity={Number(node.light_energy) || 1}
        castShadow
      />
    );
  }
  if (kind === "OmniLight3D") {
    return (
      <pointLight
        position={position}
        color={node.light_color || "#ffffff"}
        intensity={Number(node.light_energy) || 1}
        distance={20}
      />
    );
  }
  if (kind === "Camera3D") return null;

  const asset = node.asset;
  const body = GLB_ASSETS.has(asset)
    ? <GlbModel asset={asset} />
    : <PrimitiveMesh asset={asset} mat={node.material} />;

  return (
    <group
      position={position}
      rotation={toEuler(node.rotation)}
      scale={toScale(node.scale)}
      name={node.name}
    >
      {body}
    </group>
  );
}

/**
 * Flatten the spec's node tree into a flat array (with accumulated transforms).
 * Iterative — no self-recursive React components.
 */
function flattenForRender(nodes) {
  const out = [];
  const stack = [];
  for (let i = (nodes || []).length - 1; i >= 0; i--) {
    stack.push({ node: nodes[i], parentOffset: [0, 0, 0] });
  }
  let safety = 0;
  while (stack.length && safety < 5000) {
    safety++;
    const { node, parentOffset } = stack.pop();
    const p = toVec3(node.position);
    const worldPos = [
      p[0] + parentOffset[0],
      p[1] + parentOffset[1],
      p[2] + parentOffset[2],
    ];
    out.push({ ...node, position: { x: worldPos[0], y: worldPos[1], z: worldPos[2] } });
    const children = node.children || [];
    for (let i = children.length - 1; i >= 0; i--) {
      stack.push({ node: children[i], parentOffset: worldPos });
    }
  }
  return out;
}

export default function Viewport({ spec }) {
  const env = spec?.environment || {};
  const cam = spec?.camera || {};
  const camPos = useMemo(() => toVec3(cam.position, { x: 0, y: 5, z: 9 }), [cam.position]);
  const camTarget = useMemo(() => toVec3(cam.look_at, { x: 0, y: 0.5, z: 0 }), [cam.look_at]);
  const flatNodes = useMemo(() => flattenForRender(spec?.nodes || []), [spec?.nodes]);

  return (
    <Canvas
      data-testid="viewport-canvas"
      shadows
      dpr={[1, 1.5]}
      camera={{ position: camPos, fov: 50, near: 0.1, far: 200 }}
      style={{ background: env.sky_color || "#0b0b14" }}
    >
      <color attach="background" args={[env.sky_color || "#0b0b14"]} />
      <fog attach="fog" args={[env.sky_color || "#0b0b14", 25, 80]} />

      <ambientLight
        color={env.ambient_color || "#202030"}
        intensity={Number(env.ambient_energy) || 0.4}
      />
      <hemisphereLight args={["#445", "#221", 0.25]} />

      <Suspense fallback={null}>
        {flatNodes.map((n, i) => (
          <NodeRender key={(n.id || n.name) + ":" + i} node={n} />
        ))}
      </Suspense>

      <Grid
        args={[40, 40]}
        cellSize={1}
        cellThickness={0.6}
        cellColor="#27272A"
        sectionSize={5}
        sectionThickness={1}
        sectionColor="#3F3F46"
        fadeDistance={40}
        fadeStrength={1.2}
        followCamera={false}
        infiniteGrid
        position={[0, 0.001, 0]}
      />

      <OrbitControls
        target={camTarget}
        enableDamping
        dampingFactor={0.08}
        minDistance={2}
        maxDistance={60}
        makeDefault
      />
    </Canvas>
  );
}
