/**
 * Platform API client for the portal.
 * Handles auth token management, user context, and API calls.
 */

const API_BASE = '/api/v1';

// --- Token & User Storage ---

function getToken() {
  return localStorage.getItem('platform_token');
}

function setToken(token) {
  localStorage.setItem('platform_token', token);
}

function clearToken() {
  localStorage.removeItem('platform_token');
  localStorage.removeItem('platform_user');
}

export function getUser() {
  const raw = localStorage.getItem('platform_user');
  if (!raw) return null;
  try { return JSON.parse(raw); } catch { return null; }
}

function setUser(userData) {
  localStorage.setItem('platform_user', JSON.stringify(userData));
}

export function isAuthenticated() {
  return !!getToken();
}

export function isAdmin() {
  const user = getUser();
  if (!user) return false;
  return user.roles?.includes('admin') || user.roles?.includes('platform-admin');
}

export function isPlatformAdmin() {
  const user = getUser();
  if (!user) return false;
  return user.roles?.includes('platform-admin');
}

// --- HTTP Client ---

async function request(path, options = {}) {
  const token = getToken();
  const headers = {
    'Content-Type': 'application/json',
    ...(token && { Authorization: `Bearer ${token}` }),
    ...options.headers,
  };

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (response.status === 401) {
    clearToken();
    window.location.href = '/login';
    throw new Error('Unauthorized');
  }

  if (response.status === 403) {
    const err = await response.json().catch(() => ({}));
    throw new Error(err.detail || 'Access denied — insufficient permissions');
  }

  if (!response.ok) {
    const error = await response.json().catch(() => ({ message: response.statusText }));
    throw new Error(error.detail || error.message || `Request failed: ${response.status}`);
  }

  return response.json();
}

// --- Auth ---

export async function login(user, team, roles = ['user']) {
  const data = await request('/auth/token', {
    method: 'POST',
    body: JSON.stringify({ user, team, roles }),
  });
  setToken(data.access_token);
  setUser({ user: data.user, team: data.team, roles: data.roles });
  return data;
}

export function logout() {
  clearToken();
}

// --- Resources ---

export async function listResources(filters = {}) {
  const params = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => {
    if (value) params.set(key, value);
  });
  const query = params.toString() ? `?${params.toString()}` : '';
  return request(`/resources${query}`);
}

export async function listPendingApprovals() {
  return request('/resources/pending');
}

export async function getResource(id) {
  return request(`/resources/${id}`);
}

export async function createResource(payload) {
  return request('/resources', { method: 'POST', body: JSON.stringify(payload) });
}

export async function approveResource(id) {
  return request(`/resources/${id}/approve`, { method: 'POST' });
}

export async function rejectResource(id, reason) {
  return request(`/resources/${id}/reject?reason=${encodeURIComponent(reason)}`, { method: 'POST' });
}

export async function provisionResource(id) {
  return request(`/resources/${id}/provision`, { method: 'POST' });
}

export async function deleteResource(id) {
  return request(`/resources/${id}`, { method: 'DELETE' });
}

export async function getCompliance(id) {
  return request(`/resources/${id}/compliance`);
}

export async function getEvents(id) {
  return request(`/resources/${id}/events`);
}

// --- Operations ---

export async function listOperations() {
  return request('/operations');
}

export async function runOperation(name) {
  return request(`/operations/${name}/run`, { method: 'POST' });
}

export async function runAllOperations() {
  return request('/operations/run-all', { method: 'POST' });
}
