import React, { useState } from "react";
import { GithubLogo, X, ArrowSquareOut, CheckCircle, Spinner } from "@phosphor-icons/react";
import { exportToGithub } from "../../lib/api";

const DEFAULT_REPO = "sid7985/game-new";
const PAT_STORAGE_KEY = "aigf:gh_pat";

export default function GithubDeployModal({ project_id, open, onClose }) {
  const [pat, setPat] = useState(() => {
    try {
      return sessionStorage.getItem(PAT_STORAGE_KEY) || "";
    } catch {
      return "";
    }
  });
  const [repoName, setRepoName] = useState(DEFAULT_REPO);
  const [isPrivate, setIsPrivate] = useState(true);
  const [commitMsg, setCommitMsg] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [rememberPat, setRememberPat] = useState(true);

  if (!open) return null;

  const handleDeploy = async (e) => {
    e.preventDefault();
    if (!pat.trim() || !repoName.trim() || loading) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      if (rememberPat) {
        try { sessionStorage.setItem(PAT_STORAGE_KEY, pat.trim()); } catch { /* ignore */ }
      } else {
        try { sessionStorage.removeItem(PAT_STORAGE_KEY); } catch { /* ignore */ }
      }
      const res = await exportToGithub(project_id, {
        pat: pat.trim(),
        repo_name: repoName.trim(),
        private: isPrivate,
        commit_message: commitMsg.trim() || null,
      });
      setResult(res);
    } catch (err) {
      const detail =
        err?.response?.data?.detail ||
        err?.message ||
        "GitHub deploy failed.";
      setError(typeof detail === "string" ? detail : "GitHub deploy failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      className="fixed inset-0 bg-black/70 backdrop-blur-sm flex items-center justify-center z-50 p-4"
      onClick={onClose}
      data-testid="github-deploy-modal"
    >
      <div
        className="bg-[#141414] border border-[#27272A] rounded-md w-full max-w-md flex flex-col shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-[#27272A]">
          <div className="flex items-center gap-2">
            <GithubLogo size={18} weight="fill" />
            <div className="font-mono text-xs uppercase tracking-widest text-[#FAFAFA]">
              Deploy to GitHub
            </div>
          </div>
          <button
            data-testid="github-modal-close"
            onClick={onClose}
            className="text-[#71717A] hover:text-[#FAFAFA] transition-colors"
            aria-label="Close"
          >
            <X size={16} weight="bold" />
          </button>
        </div>

        {result ? (
          <div className="p-5 flex flex-col gap-3" data-testid="github-deploy-success">
            <div className="flex items-center gap-2 text-[#9CCC65]">
              <CheckCircle size={18} weight="fill" />
              <span className="font-mono text-xs uppercase tracking-widest">
                {result.created_new_repo ? "Repo created · pushed" : "Pushed"}
              </span>
            </div>
            <div className="text-sm text-[#A1A1AA]">
              {result.file_count} files committed to <code className="text-[#FAFAFA]">{repoName}</code>.
            </div>
            <div className="font-mono text-[10px] text-[#52525B]">
              commit {result.commit_sha?.slice(0, 7)}
            </div>
            <a
              data-testid="github-deploy-view-repo"
              href={result.repo_url}
              target="_blank"
              rel="noreferrer"
              className="mt-2 inline-flex items-center gap-2 self-start bg-[#00E5FF]/10 hover:bg-[#00E5FF]/20 text-[#00E5FF] text-xs font-mono uppercase tracking-wider px-3 py-2 rounded-sm transition-colors border border-[#00E5FF]/30"
            >
              <ArrowSquareOut size={12} weight="bold" />
              Open in GitHub
            </a>
            <div className="flex justify-end pt-2">
              <button
                onClick={onClose}
                data-testid="github-modal-done"
                className="text-xs font-mono uppercase tracking-wider text-[#71717A] hover:text-[#FAFAFA] transition-colors"
              >
                Done
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleDeploy} className="p-5 flex flex-col gap-4">
            <div className="flex flex-col gap-1">
              <label className="text-[10px] font-mono uppercase tracking-widest text-[#71717A]">
                Personal Access Token
              </label>
              <input
                data-testid="github-pat-input"
                type="password"
                value={pat}
                onChange={(e) => setPat(e.target.value)}
                placeholder="ghp_..."
                autoComplete="new-password"
                className="bg-[#09090B] border border-[#27272A] focus:border-[#478CBF] rounded-sm px-3 py-2 text-sm text-[#FAFAFA] placeholder:text-[#52525B] focus:outline-none transition-colors font-mono"
              />
              <div className="text-[10px] text-[#52525B] mt-1">
                Needs <code>repo</code> scope.{" "}
                <a
                  href="https://github.com/settings/tokens/new?scopes=repo&description=AI%20GameForge"
                  target="_blank" rel="noreferrer"
                  className="text-[#00E5FF] hover:underline"
                >
                  Create a PAT →
                </a>
              </div>
            </div>

            <div className="flex flex-col gap-1">
              <label className="text-[10px] font-mono uppercase tracking-widest text-[#71717A]">
                Repository
              </label>
              <input
                data-testid="github-repo-input"
                type="text"
                value={repoName}
                onChange={(e) => setRepoName(e.target.value)}
                placeholder="owner/repo or repo-name"
                className="bg-[#09090B] border border-[#27272A] focus:border-[#478CBF] rounded-sm px-3 py-2 text-sm text-[#FAFAFA] placeholder:text-[#52525B] focus:outline-none transition-colors font-mono"
              />
              <div className="text-[10px] text-[#52525B] mt-1">
                Will create the repo if it doesn&apos;t exist.
              </div>
            </div>

            <div className="flex flex-col gap-1">
              <label className="text-[10px] font-mono uppercase tracking-widest text-[#71717A]">
                Commit message <span className="lowercase text-[#52525B]">(optional)</span>
              </label>
              <input
                data-testid="github-commit-input"
                type="text"
                value={commitMsg}
                onChange={(e) => setCommitMsg(e.target.value)}
                placeholder="AI GameForge: deploy …"
                className="bg-[#09090B] border border-[#27272A] focus:border-[#478CBF] rounded-sm px-3 py-2 text-sm text-[#FAFAFA] placeholder:text-[#52525B] focus:outline-none transition-colors"
              />
            </div>

            <div className="flex items-center justify-between text-[11px]">
              <label className="inline-flex items-center gap-2 text-[#A1A1AA] cursor-pointer">
                <input
                  data-testid="github-private-checkbox"
                  type="checkbox"
                  checked={isPrivate}
                  onChange={(e) => setIsPrivate(e.target.checked)}
                  className="accent-[#478CBF]"
                />
                Private (new repos)
              </label>
              <label className="inline-flex items-center gap-2 text-[#A1A1AA] cursor-pointer">
                <input
                  data-testid="github-remember-pat-checkbox"
                  type="checkbox"
                  checked={rememberPat}
                  onChange={(e) => setRememberPat(e.target.checked)}
                  className="accent-[#478CBF]"
                />
                Remember PAT this session
              </label>
            </div>

            {error && (
              <div
                data-testid="github-deploy-error"
                className="text-[#f87171] text-xs font-mono bg-[#2a1414] border border-[#5a1f1f] rounded-sm px-3 py-2"
              >
                {error}
              </div>
            )}

            <div className="flex items-center justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={onClose}
                className="text-xs font-mono uppercase tracking-wider text-[#71717A] hover:text-[#FAFAFA] px-3 py-2 transition-colors"
              >
                Cancel
              </button>
              <button
                data-testid="github-deploy-submit"
                type="submit"
                disabled={loading || !pat.trim() || !repoName.trim()}
                className="bg-[#9CCC65] hover:bg-[#7CB342] disabled:bg-[#27272A] disabled:text-[#52525B] text-[#0e1a0a] text-xs font-mono uppercase tracking-widest px-4 py-2 rounded-sm flex items-center gap-2 transition-colors"
              >
                {loading ? <Spinner size={12} className="animate-spin" /> : <GithubLogo size={12} weight="bold" />}
                {loading ? "Pushing…" : "Deploy"}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
