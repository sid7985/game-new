import React, { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  createProject,
  deleteProject,
  listProjects,
} from "../lib/api";
import { useAuth } from "../context/AuthContext";
import {
  Plus,
  Cube,
  SignOut,
  TrashSimple,
  ArrowRight,
  Sparkle,
} from "@phosphor-icons/react";

function ProjectCard({ project, onOpen, onDelete }) {
  return (
    <div
      data-testid={`project-card-${project.project_id}`}
      className="group border border-[#27272A] bg-[#141414] hover:bg-[#18181B] hover:border-[#3F3F46] rounded-sm transition-colors flex flex-col"
    >
      <div
        className="aspect-video relative flex items-center justify-center overflow-hidden"
        style={{
          background:
            "radial-gradient(circle at 30% 25%, rgba(71,140,191,0.25) 0%, transparent 55%), #0b0b14",
        }}
      >
        <Cube size={36} color="#478CBF" weight="duotone" />
        <div className="absolute inset-0 pointer-events-none"
          style={{
            backgroundImage:
              "linear-gradient(#1a1a1a 1px, transparent 1px), linear-gradient(90deg, #1a1a1a 1px, transparent 1px)",
            backgroundSize: "32px 32px",
            maskImage:
              "radial-gradient(ellipse at center, black 30%, transparent 75%)",
            opacity: 0.4,
          }}
        />
      </div>
      <div className="p-3 flex items-center gap-2">
        <div className="flex-1 min-w-0">
          <div className="text-sm text-[#FAFAFA] truncate">{project.name}</div>
          <div className="text-[10px] font-mono uppercase tracking-widest text-[#52525B] mt-0.5">
            {new Date(project.updated_at).toLocaleDateString()}
          </div>
        </div>
        <button
          data-testid={`open-project-${project.project_id}`}
          onClick={() => onOpen(project.project_id)}
          className="text-[#71717A] hover:text-[#00E5FF] transition-colors"
          aria-label="Open project"
        >
          <ArrowRight size={16} weight="bold" />
        </button>
        <button
          data-testid={`delete-project-${project.project_id}`}
          onClick={() => onDelete(project.project_id)}
          className="text-[#52525B] hover:text-[#ef4444] transition-colors"
          aria-label="Delete project"
        >
          <TrashSimple size={14} weight="bold" />
        </button>
      </div>
    </div>
  );
}

export default function Dashboard() {
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const [projects, setProjects] = useState([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const list = await listProjects();
      setProjects(list);
    } catch (e) {
      console.error("listProjects failed", e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const handleCreate = async () => {
    if (creating) return;
    setCreating(true);
    try {
      const p = await createProject(null);
      navigate(`/forge/${p.project_id}`);
    } finally {
      setCreating(false);
    }
  };

  const handleOpen = (id) => navigate(`/forge/${id}`);

  const handleDelete = async (id) => {
    if (!window.confirm("Delete this project? This cannot be undone.")) return;
    await deleteProject(id);
    setProjects((ps) => ps.filter((p) => p.project_id !== id));
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  return (
    <div
      data-testid="dashboard-page"
      className="min-h-screen w-screen bg-[#09090B] text-[#FAFAFA]"
    >
      <header className="h-12 border-b border-[#27272A] flex items-center px-6 sticky top-0 bg-[#09090B] z-10">
        <div className="flex items-center gap-2">
          <Cube size={18} weight="duotone" color="#478CBF" />
          <span className="font-mono text-xs tracking-tight">
            <span className="text-[#FAFAFA]">AI</span>
            <span className="text-[#478CBF]">·</span>
            <span className="text-[#A1A1AA]">GameForge</span>
          </span>
        </div>
        <div className="ml-auto flex items-center gap-3">
          {user && (
            <div className="flex items-center gap-2 text-xs text-[#A1A1AA]" data-testid="dashboard-user-info">
              <div className="w-6 h-6 rounded-full overflow-hidden bg-[#27272A] border border-[#3F3F46] flex items-center justify-center text-[10px] uppercase font-mono">
                {user.picture ? (
                  <img src={user.picture} alt="" className="w-full h-full object-cover" />
                ) : (
                  user.name?.[0] || user.email?.[0] || "U"
                )}
              </div>
              <span className="font-mono">{user.email}</span>
            </div>
          )}
          <button
            data-testid="dashboard-logout-button"
            onClick={handleLogout}
            className="text-[#71717A] hover:text-[#FAFAFA] transition-colors"
            aria-label="Sign out"
          >
            <SignOut size={14} weight="bold" />
          </button>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-6 py-10">
        <div className="flex items-end justify-between mb-8">
          <div>
            <div className="font-mono text-[10px] uppercase tracking-[0.3em] text-[#478CBF] mb-2">
              · Workspace
            </div>
            <h1 className="text-3xl font-medium tracking-tight">Your Scenes</h1>
            <p className="text-[#71717A] text-sm mt-1">
              Each scene is a Godot 4 project waiting to happen.
            </p>
          </div>
          <button
            data-testid="new-project-button"
            onClick={handleCreate}
            disabled={creating}
            className="bg-[#478CBF] hover:bg-[#36729F] disabled:bg-[#27272A] text-white text-xs font-mono uppercase tracking-wider px-4 py-2 rounded-sm flex items-center gap-2 transition-colors"
          >
            <Plus size={14} weight="bold" />
            {creating ? "Creating…" : "New Scene"}
          </button>
        </div>

        {loading ? (
          <div className="text-[#52525B] font-mono text-xs">Loading projects…</div>
        ) : projects.length === 0 ? (
          <div
            data-testid="dashboard-empty-state"
            className="border border-dashed border-[#27272A] rounded-sm py-16 px-8 text-center bg-[#0b0b0e]"
          >
            <Sparkle size={28} weight="duotone" color="#478CBF" className="mx-auto" />
            <div className="text-base text-[#FAFAFA] mt-4">No scenes yet.</div>
            <div className="text-sm text-[#71717A] mt-1">
              Spin up your first AI-generated 3D scene in seconds.
            </div>
            <button
              data-testid="dashboard-empty-create-button"
              onClick={handleCreate}
              className="mt-6 bg-[#478CBF] hover:bg-[#36729F] text-white text-xs font-mono uppercase tracking-wider px-4 py-2 rounded-sm inline-flex items-center gap-2 transition-colors"
            >
              <Plus size={14} weight="bold" /> Create your first scene
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4" data-testid="dashboard-project-grid">
            {projects.map((p) => (
              <ProjectCard
                key={p.project_id}
                project={p}
                onOpen={handleOpen}
                onDelete={handleDelete}
              />
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
