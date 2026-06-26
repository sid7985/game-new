import React from "react";
import {
  Cube,
  Globe,
  Cylinder as CylinderIcon,
  GridFour,
  Robot,
  Coin,
  Tree,
  Package,
} from "@phosphor-icons/react";
import {
  PRIMITIVES,
  GLB_ASSETS,
  PRIMITIVE_LABELS,
  GLB_LABELS,
  ASSET_TINTS,
} from "../../lib/assets";

const ICONS = {
  cube: Cube,
  sphere: Globe,
  plane: GridFour,
  capsule: CylinderIcon,
  cylinder: CylinderIcon,
  "robot.glb": Robot,
  "coin.glb": Coin,
  "tree.glb": Tree,
  "barrel.glb": Package,
  "crate.glb": Package,
};

function AssetCard({ asset, label }) {
  const Icon = ICONS[asset] || Cube;
  const tint = ASSET_TINTS[asset] || "#A1A1AA";
  return (
    <div
      data-testid={`asset-card-${asset}`}
      className="group border border-[#27272A] bg-[#18181B] hover:bg-[#27272A] hover:border-[#3F3F46] p-3 flex flex-col gap-2 cursor-default transition-colors rounded-sm select-none"
      title={`The AI can place a ${label} into your scene.`}
    >
      <div
        className="w-full aspect-square rounded-sm flex items-center justify-center border border-[#27272A]"
        style={{
          background: `radial-gradient(circle at 30% 25%, ${tint}33 0%, transparent 60%), #09090B`,
        }}
      >
        <Icon size={28} color={tint} weight="duotone" />
      </div>
      <div className="font-mono text-[10px] uppercase tracking-wider text-[#A1A1AA] leading-none">
        {label}
      </div>
    </div>
  );
}

export default function AssetLibrary() {
  return (
    <div className="flex flex-col h-full" data-testid="asset-library">
      <div className="px-4 pt-4 pb-2 border-b border-[#27272A]">
        <div className="text-[11px] uppercase tracking-wider text-[#71717A] font-mono">
          Asset Library
        </div>
        <div className="text-xs text-[#A1A1AA] mt-1">
          Reference these in your prompt.
        </div>
      </div>

      <div className="overflow-y-auto thin-scrollbar flex-1">
        <div className="px-4 pt-4 pb-2 text-[10px] uppercase tracking-widest text-[#71717A] font-mono">
          Primitives
        </div>
        <div className="grid grid-cols-2 gap-2 px-4 pb-4">
          {PRIMITIVES.map((p) => (
            <AssetCard key={p} asset={p} label={PRIMITIVE_LABELS[p]} />
          ))}
        </div>

        <div className="px-4 pt-2 pb-2 text-[10px] uppercase tracking-widest text-[#71717A] font-mono">
          Starter Models
        </div>
        <div className="grid grid-cols-2 gap-2 px-4 pb-6">
          {GLB_ASSETS.map((a) => (
            <AssetCard key={a} asset={a} label={GLB_LABELS[a]} />
          ))}
        </div>
      </div>
    </div>
  );
}
