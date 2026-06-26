import React from "react";
import { CaretRight, Eye } from "@phosphor-icons/react";

export default function ViewportOverlay({ spec, lastError }) {
  const env = spec?.environment || {};
  const nodeCount = (spec?.nodes || []).length;
  const dimension = spec?.dimension || "3D";
  return (
    <>
      <div className="absolute top-4 left-4 flex gap-2 pointer-events-none">
        <div
          data-testid="viewport-badge-dimension"
          className={`bg-[#18181B]/80 backdrop-blur-md border px-2 py-1 text-[10px] uppercase font-mono tracking-widest rounded-sm flex items-center gap-1.5 ${
            dimension === "2D"
              ? "border-[#FFB300]/40 text-[#FFB300]"
              : "border-[#478CBF]/40 text-[#478CBF]"
          }`}
        >
          {dimension}
        </div>
        <div
          data-testid="viewport-badge-scene"
          className="bg-[#18181B]/80 backdrop-blur-md border border-[#27272A] px-2 py-1 text-[10px] uppercase font-mono tracking-widest rounded-sm text-[#A1A1AA] flex items-center gap-1.5"
        >
          <Eye size={10} weight="bold" />
          <span>{spec?.scene_name || "untitled"}</span>
          <span className="text-[#52525B]">/</span>
          <span className="text-[#478CBF]">{nodeCount} nodes</span>
        </div>
        <div className="bg-[#18181B]/80 backdrop-blur-md border border-[#27272A] px-2 py-1 text-[10px] uppercase font-mono tracking-widest rounded-sm text-[#71717A] flex items-center gap-1.5">
          <span
            className="inline-block w-2 h-2 rounded-sm border border-[#3F3F46]"
            style={{ background: env.sky_color || "#0b0b14" }}
          />
          {env.sky_color || "—"}
        </div>
      </div>

      <div className="absolute bottom-4 left-4 right-4 flex items-center justify-between pointer-events-none">
        <div className="bg-[#18181B]/80 backdrop-blur-md border border-[#27272A] px-2 py-1 text-[10px] uppercase font-mono tracking-widest rounded-sm text-[#52525B] flex items-center gap-1.5">
          <span>Drag</span>
          <CaretRight size={9} weight="bold" />
          <span>orbit</span>
          <span className="text-[#3F3F46]">·</span>
          <span>Scroll</span>
          <CaretRight size={9} weight="bold" />
          <span>zoom</span>
        </div>
        {lastError && (
          <div
            data-testid="viewport-error"
            className="max-w-md bg-[#2a1414]/90 backdrop-blur-md border border-[#5a1f1f] px-3 py-1.5 text-[10px] font-mono rounded-sm text-[#fca5a5]"
          >
            {lastError}
          </div>
        )}
      </div>
    </>
  );
}
