// One small function per backend endpoint, so pages never build URLs by hand.
import { api } from './client'

export const catalog = {
  roles: () => api('/api/catalog/roles'),
  skills: () => api('/api/catalog/skills'),
  levels: () => api('/api/catalog/levels'),
}

export const events = {
  list: () => api('/api/events'),
  get: (id) => api(`/api/events/${id}`),
}

export const students = {
  me: () => api('/api/students/me'),
  create: (body) => api('/api/students/me', { method: 'POST', body }),
  update: (body) => api('/api/students/me', { method: 'PUT', body }),
  browse: (params) => api('/api/students', { params }),
  get: (id) => api(`/api/students/${id}`),
}

export const matching = {
  run: (body) => api('/api/matching/run', { method: 'POST', body }),
  skillMatch: (body) => api('/api/matching/skill-match', { method: 'POST', body }),
  weights: () => api('/api/matching/weights'),
}

export const teams = {
  mine: () => api('/api/teams/mine'),
  get: (id) => api(`/api/teams/${id}`),
  gaps: (id) => api(`/api/teams/${id}/gaps`),
  create: (body) => api('/api/teams', { method: 'POST', body }),
  setNeededRoles: (id, role_ids) => api(`/api/teams/${id}/needed-roles`, { method: 'PUT', body: { role_ids } }),
  openSlot: (id) => api(`/api/teams/${id}/open-slot`, { method: 'POST' }),
  leave: (id) => api(`/api/teams/${id}/leave`, { method: 'POST' }),
  addTask: (id, body) => api(`/api/teams/${id}/tasks`, { method: 'POST', body }),
  updateTask: (id, taskId, body) => api(`/api/teams/${id}/tasks/${taskId}`, { method: 'PATCH', body }),
  deleteTask: (id, taskId) => api(`/api/teams/${id}/tasks/${taskId}`, { method: 'DELETE' }),
  addLink: (id, body) => api(`/api/teams/${id}/links`, { method: 'POST', body }),
  deleteLink: (id, linkId) => api(`/api/teams/${id}/links/${linkId}`, { method: 'DELETE' }),
  checklists: (id) => api(`/api/teams/${id}/checklists`),
  createChecklist: (id, body) => api(`/api/teams/${id}/checklists`, { method: 'POST', body }),
  renameChecklist: (id, checklistId, body) => api(`/api/teams/${id}/checklists/${checklistId}`, { method: 'PATCH', body }),
  deleteChecklist: (id, checklistId) => api(`/api/teams/${id}/checklists/${checklistId}`, { method: 'DELETE' }),
  addChecklistItem: (id, checklistId, body) => api(`/api/teams/${id}/checklists/${checklistId}/items`, { method: 'POST', body }),
  updateChecklistItem: (id, checklistId, itemId, body) => api(`/api/teams/${id}/checklists/${checklistId}/items/${itemId}`, { method: 'PATCH', body }),
  deleteChecklistItem: (id, checklistId, itemId) => api(`/api/teams/${id}/checklists/${checklistId}/items/${itemId}`, { method: 'DELETE' }),
  notes: (id) => api(`/api/teams/${id}/notes`),
  createNote: (id, body) => api(`/api/teams/${id}/notes`, { method: 'POST', body }),
  updateNote: (id, noteId, body) => api(`/api/teams/${id}/notes/${noteId}`, { method: 'PATCH', body }),
  deleteNote: (id, noteId) => api(`/api/teams/${id}/notes/${noteId}`, { method: 'DELETE' }),
  activity: (id) => api(`/api/teams/${id}/activity`),
}

export const invitations = {
  list: (box, status) => api('/api/invitations', { params: { box, status } }),
  send: (body) => api('/api/invitations', { method: 'POST', body }),
  respond: (id, accept) => api(`/api/invitations/${id}/respond`, { method: 'POST', body: { accept } }),
  withdraw: (id) => api(`/api/invitations/${id}/withdraw`, { method: 'POST' }),
}

export const notifications = {
  list: (params) => api('/api/notifications', { params }),
  readAll: () => api('/api/notifications/read-all', { method: 'POST' }),
  read: (id) => api(`/api/notifications/${id}/read`, { method: 'POST' }),
  settings: () => api('/api/notifications/settings'),
  saveSettings: (body) => api('/api/notifications/settings', { method: 'PUT', body }),
}

export const connections = {
  list: (status) => api('/api/connections', { params: status ? { status } : {} }),
  send: (body) => api('/api/connections', { method: 'POST', body }),
  respond: (id, accept) => api(`/api/connections/${id}/respond`, { method: 'POST', body: { accept } }),
  withdraw: (id) => api(`/api/connections/${id}/withdraw`, { method: 'POST' }),
  disconnect: (id) => api(`/api/connections/${id}`, { method: 'DELETE' }),
}

export const chats = {
  list: () => api('/api/chats'),
  messages: (id, after) => api(`/api/chats/${id}/messages`, { params: after ? { after } : {} }),
  send: (id, body) => api(`/api/chats/${id}/messages`, { method: 'POST', body: { body } }),
  read: (id) => api(`/api/chats/${id}/read`, { method: 'POST' }),
  deleteMessage: (id) => api(`/api/messages/${id}`, { method: 'DELETE' }),
  reportMessage: (id, body) => api(`/api/messages/${id}/report`, { method: 'POST', body }),
}

export const safety = {
  block: (student_id) => api('/api/safety/block', { method: 'POST', body: { student_id } }),
  unblock: (id) => api(`/api/safety/block/${id}`, { method: 'DELETE' }),
  blocks: () => api('/api/safety/blocks'),
  report: (body) => api('/api/safety/report', { method: 'POST', body }),
}
