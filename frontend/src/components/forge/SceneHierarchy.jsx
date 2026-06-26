import React from "react";
import {
  CaretRight,
  Cube,
  Person,
  HouseSimple,
  Wind,
  Sun,
  Lightbulb,
  VideoCamera,
  Stack,
} from "@phosphor-icons/react";

const KIND_ICONS = {
  MeshInstance3D: Cube,
  CharacterBody3D: Person,
  StaticBody3D: HouseSimple,
  RigidBody3D: Wind,
  Area3D: Stack,
  Camera3D: VideoCamera,
  DirectionalLight3D: Sun,
  OmniLight3D: Lightbulb,
  Node3D: Stack,
};

/**
 * Flatten the node tree into a depth-annotated list iteratively so we can
 * render with a single .map() (no self-recursive React components, which
 * trip up some Babel traversal plugins).
 */
function flattenNodes(nodes) {
  const out = [];
  const stack = [];
  for (let i = (nodes || []).length - 1; i >= 0; i--) {
    stack.push({ node: nodes[i], depth: 0 });
  }
  while (stack.length) {
    const { node, depth } = stack.pop();
    out.push({ node, depth });
    const children = node.children || [];
    for (let i = children.length - 1; i >= 0; i--) {
      stack.push({ node: children[i], depth: depth + 1 });
    }
  }
  return out;
}

export default function SceneHierarchy({ spec }) {
  const flat = flattenNodes(spec?.nodes || []);
  return (
    <div className="flex flex-col h-full" data-testid="scene-hierarchy">
      <div className="px-4 pt-4 pb-2 border-b border-[#27272A]">
        <div className="text-[11px] uppercase tracking-wider text-[#71717A] font-mono">
          Scene Hierarchy
        </div>
        <div className="text-xs text-[#A1A1AA] mt-1 font-mono truncate">
          {spec?.scene_name || "—"}
        </div>
      </div>
      <div className="overflow-y-auto thin-scrollbar flex-1 py-2">
        {flat.length === 0 && (
          <div className="px-4 py-6 text-xs text-[#52525B] font-mono italic">
            No nodes yet. Describe a scene in the chat panel →
          </div>
        )}
        {flat.map(({ node, depth }, i) => {
          const Icon = KIND_ICONS[node.kind] || Stack;
          return (
            <div
              key={(node.id || node.name) + ":" + i}
              data-testid={`scene-node-${node.id || node.name}`}
              className="flex items-center gap-2 text-xs font-mono text-[#A1A1AA] hover:bg-[#27272A] hover:text-[#FAFAFA] py-1 pr-3 cursor-default"
              style={{ paddingLeft: `${12 + depth * 12}px` }}
            >
              <CaretRight size={10} className="text-[#52525B] shrink-0" weight="bold" />
              <Icon size={12} className="text-[#71717A] shrink-0" weight="duotone" />
              <span className="truncate">{node.name}</span>
              <span className="text-[#52525B] text-[10px] ml-auto shrink-0">
                {node.kind?.replace("3D", "")}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
