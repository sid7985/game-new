import React from "react";
import { DownloadSimple, SignOut, Cube, GithubLogo } from "@phosphor-icons/react";

export default function TopBar({
  projectName,
  user,
  onExport,
  isExporting,
  onDeployGithub,
  onLogout,
  onOpenDashboard,
}) {
  return (
    <header
      data-testid="top-bar"
      className="h-12 border-b border-[#27272A] flex items-center justify-between px-4 shrink-0 bg-[#09090B] z-20"
    >
      <div className="flex items-center gap-3">
        <button
          data-testid="brand-home-button"
          onClick={onOpenDashboard}
          className="flex items-center gap-2 text-[#FAFAFA] hover:text-[#00E5FF] transition-colors"
          aria-label="Open project dashboard"
        >
          <Cube size={18} weight="duotone" color="#478CBF" />
          <span className="font-mono text-xs tracking-tight">
            <span className="text-[#FAFAFA]">AI</span>
            <span className="text-[#478CBF]">·</span>
            <span className="text-[#A1A1AA]">GameForge</span>
          </span>
        </button>
        <div className="h-5 w-px bg-[#27272A]" />
        <div
          className="font-mono text-xs text-[#A1A1AA] truncate max-w-[280px]"
          data-testid="project-name-label"
          title={projectName}
        >
          {projectName || "—"}
        </div>
      </div>

      <div className="flex items-center gap-3">
        <button
          data-testid="export-godot-button"
          onClick={onExport}
          disabled={isExporting}
          className="bg-[#478CBF] hover:bg-[#36729F] disabled:bg-[#27272A] disabled:text-[#52525B] text-white text-xs font-mono px-3 py-1.5 rounded-sm flex items-center gap-2 transition-colors uppercase tracking-wider"
        >
          <DownloadSimple size={12} weight="bold" />
          {isExporting ? "Packaging…" : "Download ZIP"}
        </button>

        <button
          data-testid="deploy-github-button"
          onClick={onDeployGithub}
          className="bg-[#0E0E10] hover:bg-[#18181B] border border-[#27272A] hover:border-[#3F3F46] text-[#FAFAFA] text-xs font-mono px-3 py-1.5 rounded-sm flex items-center gap-2 transition-colors uppercase tracking-wider"
        >
          <GithubLogo size={12} weight="fill" />
          Deploy to GitHub
        </button>

        {user && (
          <div className="flex items-center gap-2 pl-3 border-l border-[#27272A]">
            <div className="w-6 h-6 rounded-full overflow-hidden bg-[#27272A] border border-[#3F3F46] flex items-center justify-center text-[10px] uppercase font-mono">
              {user.picture ? (
                <img src={user.picture} alt="" className="w-full h-full object-cover" />
              ) : (
                user.name?.[0] || user.email?.[0] || "U"
              )}
            </div>
            <button
              data-testid="logout-button"
              onClick={onLogout}
              className="text-[#71717A] hover:text-[#FAFAFA] transition-colors"
              aria-label="Sign out"
              title={user.email}
            >
              <SignOut size={14} weight="bold" />
            </button>
          </div>
        )}
      </div>
    </header>
  );
}
