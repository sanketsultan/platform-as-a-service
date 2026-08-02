/**
 * Platform API client for the portal.
 * Handles auth token management and API calls.
 */

const API_BASE = '/api/v1';

function getToken() {
  return localStorage.getItem('platform_token');
}

function setToken(token) {
  localStorage.setItem('platform_token', token);
}

function clearToken() {
  localStorage.removeItem('platform_token');
}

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

  if (!response.ok) {
    const error = await response.json().catch(() => ({ message: response.statusText }));
    throw new Error(error.detail || error.message || `Request failed: ${response.status}`);
  }

  return response.json();
}

// --- Auth ---
export async function login(user, team, roles = ['admin']) {
  const data = await request('/auth/token', {
    method: 'POST',
    body: JSON.stringify({ user, team, roles }),
  });
  setToken(data.access_token);
  return data;
}

export function logout() {
  clearToken();
}

export function isAuthenticated() {
  return !!getToken();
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

export async function getResource(id) {
  return request(`/resources/${id}`);
}

export async function createResource(payload) {
  return request('/resources', { method: 'POST', body: JSON.stringify(payload) });
}

export async function approveResource(id) {
  return request(`/resources/${id}/approve`, { method: 'POST' });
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
