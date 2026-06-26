"""
GitHub deploy: take the current project, run the deterministic Python
translator, and push the resulting Godot files to a user-owned repo
via PyGithub. The PAT is supplied in the request body and is NEVER
persisted to the database.
"""

from __future__ import annotations
import base64
import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from github import Github, GithubException, InputGitTreeElement
from pydantic import BaseModel, Field

from auth import current_user
from db import db
from godot_generator import build_project_files, validate_spec

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["github"])

# Files whose contents are text (utf-8). Everything else is treated as a
# binary blob and pushed via the create_git_blob(base64) flow so it can't
# be corrupted by the Tree API.
TEXT_EXTS = (
    ".godot", ".cfg", ".gd", ".tscn", ".md", ".gitignore", ".txt",
)


def _is_text(arcname: str) -> bool:
    if arcname == ".gitignore":
        return True
    return any(arcname.endswith(ext) for ext in TEXT_EXTS)


class GithubDeployRequest(BaseModel):
    pat: str = Field(..., min_length=20, max_length=400)
    repo_name: str = Field(..., min_length=1, max_length=100)
    private: bool = True
    commit_message: Optional[str] = Field(
        default=None, max_length=200,
        description="Optional commit subject. Defaults to a timestamped one.",
    )


class GithubDeployResponse(BaseModel):
    repo_url: str
    commit_sha: str
    file_count: int
    created_new_repo: bool


@router.post("/export-github/{project_id}", response_model=GithubDeployResponse)
async def export_to_github(project_id: str,
                           payload: GithubDeployRequest,
                           user: dict = Depends(current_user)):
    project = await db.projects.find_one(
        {"project_id": project_id, "user_id": user["user_id"]},
        {"_id": 0},
    )
    if not project:
        raise HTTPException(404, "Project not found")

    # ---- Build deterministic project files (same as ZIP export) ----
    try:
        spec = validate_spec(project["spec"])
        user_filenames = [a["filename"] for a in project.get("user_assets", [])]
        files = build_project_files(
            spec, project_id=project_id, user_filenames=user_filenames
        )
    except Exception as e:
        logger.exception("project file build failed")
        raise HTTPException(500, f"Failed to build project files: {e}")

    # ---- PyGithub flow ----
    try:
        gh = Github(payload.pat.strip())
        try:
            gh_user = gh.get_user()
            login = gh_user.login
        except GithubException:
            raise HTTPException(401, "Invalid GitHub Personal Access Token.")
        except Exception as e:
            raise HTTPException(401, f"GitHub auth failed: {e}")

        # Resolve repo: prefer owner=login/repo_name, also accept "owner/name".
        repo_name = payload.repo_name.strip()
        if "/" in repo_name:
            owner, _slash, name = repo_name.partition("/")
            try:
                repo = gh.get_repo(f"{owner}/{name}")
                created_new_repo = False
            except GithubException:
                # Fall back to creating under the authenticated user.
                repo = gh_user.create_repo(name, private=payload.private)
                created_new_repo = True
        else:
            try:
                repo = gh_user.get_repo(repo_name)
                created_new_repo = False
            except GithubException:
                repo = gh_user.create_repo(repo_name, private=payload.private)
                created_new_repo = True

        # Determine the default branch (new repos default to "main").
        target_branch = "main"

        # Try to resolve HEAD; on empty repo we'll create the initial commit.
        parent_commits = []
        base_tree = None
        head_ref = None
        try:
            head_ref = repo.get_git_ref(f"heads/{target_branch}")
            parent_commit = repo.get_git_commit(head_ref.object.sha)
            parent_commits = [parent_commit]
            base_tree = parent_commit.tree
        except GithubException:
            # Empty repo or branch doesn't exist yet.
            pass

        # Build tree elements: binary -> blob+sha, text -> inline content.
        tree_elements = []
        for arcname, data in files.items():
            if _is_text(arcname):
                try:
                    content_str = data.decode("utf-8")
                except UnicodeDecodeError:
                    content_str = ""
                tree_elements.append(InputGitTreeElement(
                    path=arcname, mode="100644", type="blob",
                    content=content_str,
                ))
            else:
                blob = repo.create_git_blob(
                    base64.b64encode(data).decode("ascii"), "base64",
                )
                tree_elements.append(InputGitTreeElement(
                    path=arcname, mode="100644", type="blob", sha=blob.sha,
                ))

        # Create tree + commit.
        if base_tree is not None:
            tree = repo.create_git_tree(tree_elements, base_tree=base_tree)
        else:
            tree = repo.create_git_tree(tree_elements)

        commit_msg = (
            payload.commit_message
            or f"AI GameForge: deploy {spec.project_name} ({datetime.now(timezone.utc).isoformat(timespec='seconds')})"
        )
        commit = repo.create_git_commit(commit_msg, tree, parent_commits)

        # Move (or create) the ref.
        if head_ref is not None:
            head_ref.edit(commit.sha)
        else:
            repo.create_git_ref(f"refs/heads/{target_branch}", commit.sha)

        # Log success metadata (NEVER the PAT).
        await db.github_deploys.insert_one({
            "project_id": project_id,
            "user_id": user["user_id"],
            "github_user": login,
            "repo_full_name": repo.full_name,
            "repo_url": repo.html_url,
            "commit_sha": commit.sha,
            "file_count": len(files),
            "created_new_repo": created_new_repo,
            "deployed_at": datetime.now(timezone.utc).isoformat(),
        })

        return GithubDeployResponse(
            repo_url=repo.html_url,
            commit_sha=commit.sha,
            file_count=len(files),
            created_new_repo=created_new_repo,
        )

    except HTTPException:
        raise
    except GithubException as e:
        # PyGithub surfaces structured info; bubble status if present.
        status = getattr(e, "status", 502)
        msg = getattr(e, "data", {}).get("message", str(e)) if hasattr(e, "data") else str(e)
        raise HTTPException(status_code=status or 502, detail=f"GitHub error: {msg}")
    except Exception as e:
        logger.exception("GitHub deploy failed")
        raise HTTPException(502, f"GitHub deploy failed: {e}")
