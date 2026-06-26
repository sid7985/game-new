import React, { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  exportProject,
  generateScene,
  getProject,
} from "../lib/api";
import { useAuth } from "../context/AuthContext";
import TopBar from "../components/forge/TopBar";
import AssetLibrary from "../components/forge/AssetLibrary";
import SceneHierarchy from "../components/forge/SceneHierarchy";
import ChatPanel from "../components/forge/ChatPanel";
import Viewport from "../components/forge/Viewport";
import ViewportOverlay from "../components/forge/ViewportOverlay";

export default function ForgeWorkspace() {
  const { project_id } = useParams();
  const navigate = useNavigate();
  const { user, logout } = useAuth();

  const [project, setProject] = useState(null);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    try {
      const p = await getProject(project_id);
      setProject(p);
    } catch (e) {
      console.error("getProject failed", e);
      navigate("/dashboard", { replace: true });
    } finally {
      setLoading(false);
    }
  }, [project_id, navigate]);

  useEffect(() => { load(); }, [load]);

  const handlePrompt = async (prompt) => {
    if (generating) return;
    setGenerating(true);
    setError(null);

    // Optimistic chat update so the user sees their message immediately.
    setProject((prev) =>
      prev
        ? {
            ...prev,
            chat_history: [
              ...(prev.chat_history || []),
              { role: "user", content: prompt, created_at: new Date().toISOString() },
            ],
          }
        : prev,
    );

    try {
      // Pass the current scene spec so the backend treats subsequent prompts
      // as refinements (Claude edits the existing scene instead of rebuilding).
      const res = await generateScene(project_id, prompt, project?.spec);
      setProject((prev) =>
        prev
          ? {
              ...prev,
              spec: res.spec,
              chat_history: res.chat_history,
              name: prev.chat_history?.length ? prev.name : (res.spec?.project_name || prev.name),
            }
          : prev,
      );
    } catch (e) {
      const detail =
        e?.response?.data?.detail ||
        e?.message ||
        "AI generation failed. Please try again.";
      setError(typeof detail === "string" ? detail : "AI generation failed.");
      // Restore optimistic update by re-fetching real history.
      try { const fresh = await getProject(project_id); setProject(fresh); } catch { /* ignore */ }
    } finally {
      setGenerating(false);
    }
  };

  const handleExport = async () => {
    if (exporting || !project) return;
    setExporting(true);
    setError(null);
    try {
      const filename = `${project.spec?.project_name || "GameForgeProject"}.zip`;
      await exportProject(project_id, filename);
    } catch (e) {
      setError("Export failed. Please try again.");
    } finally {
      setExporting(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  if (loading) {
    return (
      <div className="h-screen w-screen flex items-center justify-center bg-[#09090B] text-[#71717A] font-mono text-xs">
        Loading scene…
      </div>
    );
  }

  return (
    <div
      data-testid="forge-workspace"
      className="h-screen w-screen overflow-hidden flex flex-col bg-[#09090B] text-[#FAFAFA]"
    >
      <TopBar
        projectName={project?.name}
        user={user}
        onExport={handleExport}
        isExporting={exporting}
        onLogout={handleLogout}
        onOpenDashboard={() => navigate("/dashboard")}
      />

      <div className="flex-1 flex overflow-hidden">
        {/* Left sidebar: Asset Library + Scene Hierarchy */}
        <aside
          data-testid="left-sidebar"
          className="w-64 border-r border-[#27272A] flex flex-col bg-[#141414] shrink-0"
        >
          <div className="flex-1 min-h-0 border-b border-[#27272A]">
            <AssetLibrary />
          </div>
          <div className="flex-1 min-h-0">
            <SceneHierarchy spec={project?.spec} />
          </div>
        </aside>

        {/* Center: 3D Viewport */}
        <section
          data-testid="center-viewport"
          className="flex-1 bg-black relative overflow-hidden"
        >
          <Viewport spec={project?.spec} />
          <ViewportOverlay spec={project?.spec} lastError={error} />
        </section>

        {/* Right sidebar: AI Chat */}
        <aside
          data-testid="right-sidebar"
          className="w-96 border-l border-[#27272A] flex flex-col bg-[#141414] shrink-0"
        >
          <ChatPanel
            history={project?.chat_history || []}
            onSubmit={handlePrompt}
            isLoading={generating}
          />
        </aside>
      </div>
    </div>
  );
}
