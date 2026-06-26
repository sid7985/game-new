import React, { useCallback, useMemo, useRef, useState } from "react";
import {
  UploadSimple,
  TrashSimple,
  CaretDown,
  CaretUp,
  ImageSquare,
  MusicNotes,
  Cube,
  Play,
  Pause,
  File as FileIcon,
  Sparkle,
} from "@phosphor-icons/react";
import {
  deleteUserAsset,
  generateAsset,
  uploadUserAsset,
  userAssetUrl,
} from "../../lib/api";

const KIND_ICONS = {
  image: ImageSquare,
  audio: MusicNotes,
  model: Cube,
};

const KIND_COLORS = {
  image: "#00E5FF",
  audio: "#FFB300",
  model: "#9CCC65",
};

function formatBytes(n) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

function AudioPreview({ project_id, filename }) {
  const [playing, setPlaying] = useState(false);
  const audioRef = useRef(null);
  const toggle = (e) => {
    e.stopPropagation();
    const a = audioRef.current;
    if (!a) return;
    if (playing) {
      a.pause();
      setPlaying(false);
    } else {
      a.currentTime = 0;
      a.play().then(() => setPlaying(true)).catch(() => setPlaying(false));
    }
  };
  return (
    <>
      <audio
        ref={audioRef}
        src={userAssetUrl(project_id, filename)}
        onEnded={() => setPlaying(false)}
        preload="none"
      />
      <button
        data-testid={`asset-play-${filename}`}
        onClick={toggle}
        className="absolute inset-0 flex items-center justify-center bg-[#09090B]/40 hover:bg-[#09090B]/70 transition-colors text-[#FFB300]"
        aria-label={playing ? "Pause" : "Play"}
      >
        {playing ? <Pause size={20} weight="fill" /> : <Play size={20} weight="fill" />}
      </button>
    </>
  );
}

function AssetCard({ project_id, asset, onDelete }) {
  const Icon = KIND_ICONS[asset.kind] || FileIcon;
  const tint = KIND_COLORS[asset.kind] || "#A1A1AA";
  return (
    <div
      data-testid={`user-asset-card-${asset.filename}`}
      className="group relative w-32 shrink-0 border border-[#27272A] bg-[#18181B] hover:border-[#3F3F46] rounded-sm overflow-hidden"
    >
      <div className="relative w-full aspect-square bg-[#09090B] flex items-center justify-center overflow-hidden">
        {asset.kind === "image" ? (
          <img
            src={userAssetUrl(project_id, asset.filename)}
            alt={asset.filename}
            className="w-full h-full object-contain"
            style={{ imageRendering: "pixelated" }}
          />
        ) : (
          <div
            className="flex flex-col items-center gap-1 text-[10px] uppercase font-mono"
            style={{ color: tint }}
          >
            <Icon size={28} weight="duotone" />
            <span className="text-[#71717A]">.{asset.filename.split(".").pop()}</span>
          </div>
        )}
        {asset.kind === "audio" && (
          <AudioPreview project_id={project_id} filename={asset.filename} />
        )}
      </div>
      <div className="px-2 py-1.5 flex items-center gap-1">
        <div className="flex-1 min-w-0">
          <div className="text-[11px] text-[#FAFAFA] truncate" title={asset.filename}>
            {asset.filename}
          </div>
          <div className="text-[9px] font-mono uppercase tracking-wider text-[#52525B]">
            {formatBytes(asset.size)}
          </div>
        </div>
        <button
          data-testid={`asset-delete-${asset.filename}`}
          onClick={(e) => { e.stopPropagation(); onDelete(asset.filename); }}
          className="opacity-0 group-hover:opacity-100 text-[#52525B] hover:text-[#ef4444] transition-all"
          aria-label="Delete asset"
        >
          <TrashSimple size={12} weight="bold" />
        </button>
      </div>
    </div>
  );
}

export default function AssetManager({
  project_id,
  assets,
  onAssetsChange,
  collapsed,
  onToggleCollapsed,
}) {
  const inputRef = useRef(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState(null);
  const [dragOver, setDragOver] = useState(false);
  const [generating, setGenerating] = useState(false);

  const generateTexture = useCallback(async () => {
    const prompt = window.prompt(
      "Describe the texture or sprite you want AI to generate:",
      "seamless mossy stone floor"
    );
    if (!prompt || generating) return;
    setGenerating(true);
    setError(null);
    try {
      const created = await generateAsset(project_id, {
        type: "texture",
        prompt: prompt.trim(),
      });
      const byName = new Map((assets || []).map((a) => [a.filename, a]));
      byName.set(created.filename, created);
      onAssetsChange(Array.from(byName.values()));
    } catch (e) {
      const data = e?.response?.data;
      const detail =
        (data && typeof data === "object" && data.detail) ||
        (typeof data === "string" && data.length < 200 && data) ||
        e?.message;
      const friendly =
        e?.response?.status >= 500 && !data?.detail
          ? "AI generation temporarily unavailable. Please try again."
          : detail || "Generation failed";
      setError(String(friendly));
    } finally {
      setGenerating(false);
    }
  }, [project_id, assets, onAssetsChange, generating]);

  const uploadFiles = useCallback(
    async (files) => {
      const arr = Array.from(files || []);
      if (arr.length === 0) return;
      setUploading(true);
      setError(null);
      try {
        const next = [];
        for (const f of arr) {
          try {
            const a = await uploadUserAsset(project_id, f);
            next.push(a);
          } catch (e) {
            const detail = e?.response?.data?.detail || e?.message || "Upload failed";
            setError(String(detail));
          }
        }
        if (next.length > 0) {
          // Merge new uploads with existing (replace dupes by filename).
          const byName = new Map((assets || []).map((a) => [a.filename, a]));
          for (const a of next) byName.set(a.filename, a);
          onAssetsChange(Array.from(byName.values()));
        }
      } finally {
        setUploading(false);
      }
    },
    [project_id, assets, onAssetsChange]
  );

  const handleDelete = async (filename) => {
    setError(null);
    try {
      await deleteUserAsset(project_id, filename);
      onAssetsChange((assets || []).filter((a) => a.filename !== filename));
    } catch (e) {
      setError("Delete failed");
    }
  };

  const onDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragOver(false);
    if (e.dataTransfer?.files?.length) {
      uploadFiles(e.dataTransfer.files);
    }
  };

  const count = useMemo(() => (assets || []).length, [assets]);

  return (
    <div
      data-testid="asset-manager"
      className="bg-[#0E0E10] border-t border-[#27272A] flex flex-col"
      style={{ height: collapsed ? "36px" : "176px" }}
    >
      {/* header */}
      <button
        data-testid="asset-manager-toggle"
        onClick={onToggleCollapsed}
        className="h-9 px-4 flex items-center justify-between text-[10px] uppercase tracking-widest font-mono text-[#71717A] hover:text-[#FAFAFA] transition-colors shrink-0"
      >
        <div className="flex items-center gap-2">
          <span>Asset Manager</span>
          <span className="text-[#52525B]">·</span>
          <span className="text-[#A1A1AA]">{count} uploaded</span>
          {uploading && (
            <span className="text-[#00E5FF] normal-case tracking-normal ml-2">
              uploading…
            </span>
          )}
          {generating && (
            <span className="text-[#FFB300] normal-case tracking-normal ml-2">
              generating…
            </span>
          )}
          {error && (
            <span className="text-[#f87171] normal-case tracking-normal ml-2 max-w-md truncate">
              {error}
            </span>
          )}
        </div>
        {collapsed ? <CaretUp size={12} weight="bold" /> : <CaretDown size={12} weight="bold" />}
      </button>

      {!collapsed && (
        <div
          data-testid="asset-manager-body"
          onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
          onDragLeave={() => setDragOver(false)}
          onDrop={onDrop}
          className={`flex-1 flex items-stretch gap-2 px-4 pb-3 overflow-x-auto thin-scrollbar transition-colors ${
            dragOver ? "bg-[#00E5FF]/[0.04]" : ""
          }`}
        >
          <button
            data-testid="asset-upload-button"
            type="button"
            onClick={() => inputRef.current?.click()}
            className="w-32 shrink-0 border border-dashed border-[#3F3F46] rounded-sm bg-[#141414] hover:bg-[#18181B] hover:border-[#00E5FF] text-[#71717A] hover:text-[#00E5FF] transition-colors flex flex-col items-center justify-center gap-2 cursor-pointer"
            disabled={uploading}
          >
            <UploadSimple size={20} weight="bold" />
            <div className="text-[10px] uppercase tracking-widest font-mono leading-tight text-center">
              {dragOver ? "Drop to upload" : "Upload or drop"}
            </div>
            <div className="text-[9px] text-[#52525B] font-mono">
              png · jpg · glb · wav · mp3
            </div>
          </button>

          <button
            data-testid="asset-generate-button"
            type="button"
            onClick={generateTexture}
            disabled={generating}
            className="w-32 shrink-0 border border-dashed border-[#3F3F46] rounded-sm bg-[#141414] hover:bg-[#18181B] hover:border-[#FFB300] text-[#71717A] hover:text-[#FFB300] disabled:opacity-50 transition-colors flex flex-col items-center justify-center gap-2 cursor-pointer"
          >
            <Sparkle size={20} weight="duotone" />
            <div className="text-[10px] uppercase tracking-widest font-mono leading-tight text-center">
              {generating ? "Generating…" : "AI Generate"}
            </div>
            <div className="text-[9px] text-[#52525B] font-mono">
              nano banana
            </div>
          </button>
          <input
            ref={inputRef}
            type="file"
            multiple
            accept=".png,.jpg,.jpeg,.webp,.glb,.gltf,.wav,.mp3,.ogg"
            className="hidden"
            data-testid="asset-upload-input"
            onChange={(e) => uploadFiles(e.target.files)}
          />

          {(assets || []).map((a) => (
            <AssetCard
              key={a.filename}
              project_id={project_id}
              asset={a}
              onDelete={handleDelete}
            />
          ))}
        </div>
      )}
    </div>
  );
}
