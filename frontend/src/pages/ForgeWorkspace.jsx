import React, { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  exportProject,
  generateScene,
  getProject,
  listUserAssets,
} from "../lib/api";
import { useAuth } from "../context/AuthContext";
import TopBar from "../components/forge/TopBar";
import AssetLibrary from "../components/forge/AssetLibrary";
import SceneHierarchy from "../components/forge/SceneHierarchy";
import ChatPanel from "../components/forge/ChatPanel";
import Viewport from "../components/forge/Viewport";
import ViewportOverlay from "../components/forge/ViewportOverlay";
import AssetManager from "../components/forge/AssetManager";
import GithubDeployModal from "../components/forge/GithubDeployModal";

export default function ForgeWorkspace() {
  const { project_id } = useParams();
  const navigate = useNavigate();
  const { user, logout } = useAuth();

  const [project, setProject] = useState(null);
  const [userAssets, setUserAssets] = useState([]);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState(null);
  const [assetMgrCollapsed, setAssetMgrCollapsed] = useState(false);
  const [githubOpen, setGithubOpen] = useState(false);

  const loadProject = useCallback(async () => {
    try {
      const [p, assets] = await Promise.all([
        getProject(project_id),
        listUserAssets(project_id),
      ]);
      setProject(p);
      setUserAssets(assets);
    } catch (e) {
      console.error("loadProject failed", e);
      navigate("/dashboard", { replace: true });
    } finally {
      setLoading(false);
    }
  }, [project_id, navigate]);

  useEffect(() => { loadProject(); }, [loadProject]);

  const handlePrompt = async (prompt) => {
    if (generating) return;
    setGenerating(true);
    setError(null);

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
      const res = await generateScene(project_id, prompt, project?.spec);
      setProject((prev) => {
        if (!prev) return prev;
        // ask_user response: don't touch the spec; just sync chat history.
        if (res.ask_user) {
          return { ...prev, chat_history: res.chat_history };
        }
        return {
          ...prev,
          spec: res.spec || prev.spec,
          chat_history: res.chat_history,
          name: prev.chat_history?.length ? prev.name : (res.spec?.project_name || prev.name),
        };
      });
    } catch (e) {
      const detail =
        e?.response?.data?.detail ||
        e?.message ||
        "AI generation failed. Please try again.";
      setError(typeof detail === "string" ? detail : "AI generation failed.");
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
        onDeployGithub={() => setGithubOpen(true)}
        onLogout={handleLogout}
        onOpenDashboard={() => navigate("/dashboard")}
      />

      <GithubDeployModal
        project_id={project_id}
        open={githubOpen}
        onClose={() => setGithubOpen(false)}
      />

      <div className="flex-1 flex overflow-hidden">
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

        <section
          data-testid="center-viewport"
          className="flex-1 flex flex-col bg-black relative overflow-hidden"
        >
          <div className="flex-1 relative overflow-hidden">
            <Viewport
              spec={project?.spec}
              project_id={project_id}
              userAssets={userAssets}
            />
            <ViewportOverlay spec={project?.spec} lastError={error} />
          </div>
          <AssetManager
            project_id={project_id}
            assets={userAssets}
            onAssetsChange={setUserAssets}
            collapsed={assetMgrCollapsed}
            onToggleCollapsed={() => setAssetMgrCollapsed((c) => !c)}
          />
        </section>

        <aside
          data-testid="right-sidebar"
          className="w-96 border-l border-[#27272A] flex flex-col bg-[#141414] shrink-0"
        >
          <ChatPanel
            history={project?.chat_history || []}
            onSubmit={handlePrompt}
            isLoading={generating}
            userAssetCount={userAssets.length}
          />
        </aside>
      </div>
    </div>
  );
}
