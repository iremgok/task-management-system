// REST JSON API istemcisi. Tüm sunucu iletişimi buradan geçer.

export class ApiError extends Error {
  constructor(message, status = 0, field = null) {
    super(message);
    this.status = status;
    this.field = field;
  }
}

async function request(path, { method = "GET", body } = {}) {
  const options = { method, headers: { Accept: "application/json" } };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(path, options);
  } catch {
    throw new ApiError("Sunucuya ulaşılamadı. Bağlantınızı kontrol edip tekrar deneyin.");
  }
  let data = null;
  try { data = await res.json(); } catch { /* gövde yok */ }
  if (!res.ok) {
    throw new ApiError(data?.error || `İstek başarısız oldu (${res.status}).`, res.status, data?.field || null);
  }
  return data;
}

const get = (path) => request(path);
const post = (path, body) => request(path, { method: "POST", body });
const put = (path, body) => request(path, { method: "PUT", body });
const del = (path) => request(path, { method: "DELETE" });

export const Api = {
  projects: {
    list: () => get("/api/projects"),
    create: (data) => post("/api/projects", data),
    update: (id, data) => put(`/api/projects/${id}`, data),
    remove: (id) => del(`/api/projects/${id}`),
  },
  people: {
    list: () => get("/api/people"),
    create: (data) => post("/api/people", data),
    update: (id, data) => put(`/api/people/${id}`, data),
    remove: (id) => del(`/api/people/${id}`),
  },
  members: {
    add: (projectId, personId) => post(`/api/projects/${projectId}/members`, { person_id: personId }),
    remove: (projectId, personId) => del(`/api/projects/${projectId}/members/${personId}`),
  },
  tasks: {
    board: (projectId) => get(`/api/projects/${projectId}/tasks`),
    create: (projectId, data) => post(`/api/projects/${projectId}/tasks`, data),
    update: (id, data) => put(`/api/tasks/${id}`, data),
    remove: (id) => del(`/api/tasks/${id}`),
    setStatus: (id, status) => put(`/api/tasks/${id}/status`, { status }),
    setAssignee: (id, personId) => put(`/api/tasks/${id}/assignee`, { assigned_person_id: personId }),
  },
  notifications: {
    list: () => get("/api/notifications"),
    run: () => post("/api/notifications/run", {}),
  },
};
