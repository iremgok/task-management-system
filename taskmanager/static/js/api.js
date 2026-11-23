// REST JSON API istemcisi. Tüm sunucu iletişimi buradan geçer.
// * Her isteğe CSRF koruması için `X-Requested-With: fetch` başlığı eklenir.
// * Oturum sona erdiyse (401) kullanıcı giriş ekranına yönlendirilir.

export class ApiError extends Error {
  constructor(message, status = 0, field = null) {
    super(message);
    this.status = status;
    this.field = field;
  }
}

async function request(path, { method = "GET", body, form, redirectOn401 = true } = {}) {
  const options = { method, headers: { Accept: "application/json", "X-Requested-With": "fetch" }, credentials: "same-origin" };
  if (form) {
    options.body = form; // multipart/form-data (sınırı tarayıcı belirler)
  } else if (body !== undefined) {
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
  if (res.status === 401 && redirectOn401) {
    window.location.href = "/login?expired=1";
    throw new ApiError(data?.error || "Oturumunuz sona erdi.", 401);
  }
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
  auth: {
    config: () => request("/api/auth/config", { redirectOn401: false }),
    me: () => get("/api/auth/me"),
    login: (data) => request("/api/auth/login", { method: "POST", body: data, redirectOn401: false }),
    register: (data) => request("/api/auth/register", { method: "POST", body: data, redirectOn401: false }),
    logout: () => request("/api/auth/logout", { method: "POST", body: {}, redirectOn401: false }),
  },
  me: {
    update: (data) => put("/api/me", data),
    changePassword: (data) => put("/api/me/password", data),
    uploadAvatar: (file) => {
      const form = new FormData();
      form.append("avatar", file);
      return request("/api/me/avatar", { method: "POST", form });
    },
    removeAvatar: () => del("/api/me/avatar"),
    remove: (data) => post("/api/me/delete", data),
    preferences: (data) => put("/api/me/preferences", data),
  },
  notePages: {
    list: () => get("/api/note-pages"),
    default: () => get("/api/note-pages/default"),
    get: (id) => get(`/api/note-pages/${id}`),
    create: (data) => post("/api/note-pages", data),
    update: (id, data) => put(`/api/note-pages/${id}`, data),
    remove: (id) => del(`/api/note-pages/${id}`),
  },
  projects: {
    list: ({ archived = false } = {}) => get(`/api/projects${archived ? "?archived=1" : ""}`),
    create: (data) => post("/api/projects", data),
    update: (id, data) => put(`/api/projects/${id}`, data),
    archive: (id) => post(`/api/projects/${id}/archive`, {}),
    restore: (id) => post(`/api/projects/${id}/restore`, {}),
  },
  columns: {
    create: (projectId, data) => post(`/api/projects/${projectId}/columns`, data),
    update: (id, data) => put(`/api/columns/${id}`, data),
    remove: (id, target) => del(`/api/columns/${id}${target ? `?target=${target}` : ""}`),
    setCollapsed: (id, collapsed) => put(`/api/columns/${id}/collapsed`, { collapsed }),
  },
  people: {
    list: ({ includeInactive = false } = {}) => get(`/api/people${includeInactive ? "?include_inactive=1" : ""}`),
    create: (data) => post("/api/people", data),
    update: (id, data) => put(`/api/people/${id}`, data),
    deactivate: (id) => post(`/api/people/${id}/deactivate`, {}),
    deactivateMany: (ids) => post("/api/people/deactivate", { person_ids: ids }),
    activate: (id) => post(`/api/people/${id}/activate`, {}),
    performance: () => get("/api/performance"),
  },
  subtasks: {
    list: (taskId) => get(`/api/tasks/${taskId}/subtasks`),
    create: (taskId, title) => post(`/api/tasks/${taskId}/subtasks`, { title }),
    update: (id, data) => put(`/api/subtasks/${id}`, data),
    remove: (id) => del(`/api/subtasks/${id}`),
  },
  notes: {
    list: () => get("/api/notes"),
    create: (data) => post("/api/notes", data),
    update: (id, data) => put(`/api/notes/${id}`, data),
    move: (id, status, index) => put(`/api/notes/${id}/move`, { status, index }),
    remove: (id) => del(`/api/notes/${id}`),
  },
  events: {
    list: (start, end) => get(`/api/events?start=${start}&end=${end}`),
    create: (data) => post("/api/events", data),
    update: (id, data) => put(`/api/events/${id}`, data),
    remove: (id) => del(`/api/events/${id}`),
    respond: (id, response) => put(`/api/events/${id}/response`, { response }),
  },
  messages: {
    conversations: () => get("/api/conversations"),
    direct: (personId) => post("/api/conversations/direct", { person_id: personId }),
    list: (conversationId, { after, before } = {}) =>
      get(`/api/conversations/${conversationId}/messages${after ? `?after=${after}` : before ? `?before=${before}` : ""}`),
    send: (conversationId, body) => post(`/api/conversations/${conversationId}/messages`, { body }),
  },
  members: {
    list: (projectId) => get(`/api/projects/${projectId}/members`),
    add: (projectId, personId, role = "Üye") => post(`/api/projects/${projectId}/members`, { person_id: personId, role }),
    setRole: (projectId, personId, role) => put(`/api/projects/${projectId}/members/${personId}`, { role }),
    remove: (projectId, personId) => del(`/api/projects/${projectId}/members/${personId}`),
  },
  tasks: {
    board: (projectId) => get(`/api/projects/${projectId}/tasks`),
    create: (projectId, data) => post(`/api/projects/${projectId}/tasks`, data),
    update: (id, data) => put(`/api/tasks/${id}`, data),
    remove: (id) => del(`/api/tasks/${id}`),
    setStatus: (id, status) => put(`/api/tasks/${id}/status`, { status }),
    setAssignee: (id, personId) => put(`/api/tasks/${id}/assignee`, { assigned_person_id: personId }),
    moveToColumn: (id, columnId) => put(`/api/tasks/${id}/column`, { column_id: columnId }),
  },
  notifications: {
    list: () => get("/api/notifications"),
    run: () => post("/api/notifications/run", {}),
  },
};
