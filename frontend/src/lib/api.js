import axios from "axios";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
export const API = `${BACKEND_URL}/api`;

export const api = axios.create({
  baseURL: API,
  withCredentials: true, // critical for session cookie
});

// --- Auth ----------------------------------------------------------------

export async function exchangeSession(session_id) {
  const { data } = await api.post("/auth/session", { session_id });
  return data;
}

export async function getMe() {
  const { data } = await api.get("/auth/me");
  return data;
}

export async function logout() {
  await api.post("/auth/logout");
}

// --- Projects ------------------------------------------------------------

export async function listProjects() {
  const { data } = await api.get("/projects");
  return data;
}

export async function createProject(name) {
  const { data } = await api.post("/projects", { name });
  return data;
}

export async function getProject(project_id) {
  const { data } = await api.get(`/projects/${project_id}`);
  return data;
}

export async function deleteProject(project_id) {
  await api.delete(`/projects/${project_id}`);
}

export async function updateSpec(project_id, spec) {
  const { data } = await api.put(`/projects/${project_id}/spec`, { spec });
  return data;
}

// --- AI generation -------------------------------------------------------

export async function generateScene(project_id, prompt, current_spec) {
  const { data } = await api.post("/generate-scene", {
    project_id,
    prompt,
    current_spec: current_spec ?? null,
  });
  return data;
}

// --- Export --------------------------------------------------------------

export async function exportProject(project_id, filename) {
  const res = await api.post(`/export/${project_id}`, null, {
    responseType: "blob",
  });
  const url = window.URL.createObjectURL(new Blob([res.data]));
  const link = document.createElement("a");
  link.href = url;
  link.setAttribute("download", filename || "godot_project.zip");
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}

// --- User-asset uploads --------------------------------------------------

export async function listUserAssets(project_id) {
  const { data } = await api.get(`/projects/${project_id}/assets`);
  return data;
}

export async function uploadUserAsset(project_id, file) {
  const form = new FormData();
  form.append("file", file);
  const { data } = await api.post(`/projects/${project_id}/assets`, form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}

export async function deleteUserAsset(project_id, filename) {
  await api.delete(`/projects/${project_id}/assets/${encodeURIComponent(filename)}`);
}

export function userAssetUrl(project_id, filename) {
  return `${API}/projects/${project_id}/assets/${encodeURIComponent(filename)}`;
}

// --- Asset Resolution ----------------------------------------------------

export async function generateAsset(project_id, { type, prompt, filename }) {
  const { data } = await api.post(
    `/projects/${project_id}/assets/generate`,
    { type, prompt, filename: filename || null }
  );
  return data;
}

export async function fetchAsset(project_id, { type, query }) {
  const { data } = await api.post(
    `/projects/${project_id}/assets/fetch`,
    { type, query }
  );
  return data;
}

// --- GitHub Deploy -------------------------------------------------------

export async function exportToGithub(project_id, { pat, repo_name, private: isPrivate, commit_message }) {
  const { data } = await api.post(
    `/export-github/${project_id}`,
    {
      pat,
      repo_name,
      private: isPrivate ?? true,
      commit_message: commit_message || null,
    }
  );
  return data;
}
