const API_BASE = process.env.REACT_APP_API_URL || 'http://127.0.0.1:8000/api';
const ACCESS_KEY = 'medisync_access';
const REFRESH_KEY = 'medisync_refresh';

let currentUser = null;

export const setCurrentUser = (user) => {
  currentUser = user;
  if (typeof window !== 'undefined' && user) localStorage.setItem('medisync_user', JSON.stringify(user));
};

export const getCurrentUser = () => {
  if (typeof window !== 'undefined') {
    try { currentUser = JSON.parse(localStorage.getItem('medisync_user') || 'null'); } catch (_) { currentUser = null; }
  }
  return currentUser || {};
};

export const clearSession = () => {
  if (typeof window !== 'undefined') {
    sessionStorage.removeItem(ACCESS_KEY);
    sessionStorage.removeItem(REFRESH_KEY);
    localStorage.removeItem('medisync_user');
  }
  currentUser = null;
};

const jsonHeaders = () => ({
  'Content-Type': 'application/json',
  ...(sessionStorage.getItem(ACCESS_KEY) ? { Authorization: `Bearer ${sessionStorage.getItem(ACCESS_KEY)}` } : {}),
});

const parseResponse = async (response) => {
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = payload.error || payload.detail || payload.non_field_errors || payload;
    const message = typeof detail === 'string' ? detail : Object.entries(detail || {}).map(([key, value]) => `${key}: ${Array.isArray(value) ? value.join(', ') : JSON.stringify(value)}`).join(' · ');
    const error = new Error(message || `Request failed (${response.status})`);
    error.status = response.status;
    throw error;
  }
  return payload;
};

const request = async (path, method = 'GET', data) => {
  const isFormData = typeof FormData !== 'undefined' && data instanceof FormData;
  const requestHeaders = () => { const headers = jsonHeaders(); if (isFormData) delete headers['Content-Type']; return headers; };
  const options = { method, headers: requestHeaders(), ...(data === undefined ? {} : { body: isFormData ? data : JSON.stringify(data) }) };
  let response = await fetch(`${API_BASE}${path}`, options);
  if (response.status === 401 && sessionStorage.getItem(REFRESH_KEY) && path !== '/auth/refresh/') {
    const refreshResponse = await fetch(`${API_BASE}/auth/refresh/`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh: sessionStorage.getItem(REFRESH_KEY) }),
    });
    if (refreshResponse.ok) {
      const tokens = await refreshResponse.json();
      sessionStorage.setItem(ACCESS_KEY, tokens.access);
      if (tokens.refresh) sessionStorage.setItem(REFRESH_KEY, tokens.refresh);
      response = await fetch(`${API_BASE}${path}`, { ...options, headers: requestHeaders() });
    }
  }
  return parseResponse(response);
};

const query = (params = {}) => {
  const search = new URLSearchParams(params).toString();
  return search ? `?${search}` : '';
};

export const api = {
  login: (credentials) => request('/auth/login/', 'POST', credentials),
  logout: () => request('/auth/logout/', 'POST', { refresh: sessionStorage.getItem(REFRESH_KEY) }),
  registerPatient: (data) => request('/auth/register/', 'POST', data),
  getMe: () => request('/auth/me/'),
  getUsers: (role) => request(`/auth/users/${query(role ? { role } : {})}`),
  getDoctors: () => request('/doctors/'),
  getReceptionOverview: () => request('/reception/overview/'),
  getPatients: (params = {}) => request(`/patients/${query(params)}`),
  getPatientDetail: (id) => request(`/patients/${encodeURIComponent(id)}/`),
  createPatient: (data) => request('/patients/', 'POST', data),
  updatePatient: (id, data) => request(`/patients/${encodeURIComponent(id)}/`, 'PATCH', data),
  assignDoctor: (patientId, doctorId, notes = '') => request(`/patients/${encodeURIComponent(patientId)}/assign-doctor/`, 'POST', { doctor_id: doctorId, notes }),
  getPatientConsents: (patientId) => request(`/patients/${encodeURIComponent(patientId)}/consents/`),
  grantPatientConsent: (patientId, data) => request(`/patients/${encodeURIComponent(patientId)}/consents/`, 'POST', data),
  revokePatientConsent: (patientId, consentId) => request(`/patients/${encodeURIComponent(patientId)}/consents/${consentId}/`, 'DELETE'),
  getAppointments: (params = {}) => request(`/appointments/${query(params)}`),
  createAppointment: (data) => request('/appointments/', 'POST', data),
  updateAppointmentStatus: (id, status) => request(`/appointments/${id}/status/`, 'PATCH', typeof status === 'string' ? { status } : status),
  updateAppointment: (id, data) => request(`/appointments/${id}/status/`, 'PATCH', data),
  getDoctorDashboard: () => request('/doctor/dashboard/'),
  getAssignedPatients: (q = '') => request(`/doctor/assigned-patients/${query(q ? { q } : {})}`),
  getPatientHistory: (patientId) => request(`/doctor/patients/${encodeURIComponent(patientId)}/history/`),
  startPatientSession: (patientId) => request(`/doctor/patients/${encodeURIComponent(patientId)}/sessions/`, 'POST', {}),
  getPatientSessionState: (patientId) => request(`/doctor/patients/${encodeURIComponent(patientId)}/sessions/`),
  getPatientSessionRecords: (patientId, sessionId) => request(`/doctor/patients/${encodeURIComponent(patientId)}/sessions/${sessionId}/records/`),
  endPatientSession: (sessionId) => request(`/doctor/sessions/${sessionId}/end/`, 'POST', {}),
  saveSessionPrescription: (data) => request('/doctor/prescriptions/', 'POST', data),
  createConsultation: (data) => request('/doctor/consultations/', 'POST', data),
  getPrescriptions: (params = {}) => request(`/doctor/prescriptions/${query(params)}`),
  getPharmacyDashboard: () => request('/pharmacy/dashboard/'),
  createPharmacySale: (data) => request('/pharmacy/sales/', 'POST', data),
  getPharmacyPurchases: () => request('/pharmacy/purchases/'),
  createPharmacyPurchase: (data) => request('/pharmacy/purchases/', 'POST', data),
  importPharmacyMedicines: (file) => { const form = new FormData(); form.append('file', file); return request('/pharmacy/import/', 'POST', form); },
  getMedicines: (params = {}) => request(`/medicines/${query(params)}`),
  createMedicine: (data) => request('/medicines/', 'POST', data),
  updateMedicine: (id, data) => request(`/medicines/${id}/`, 'PUT', data),
  deleteMedicine: (id) => request(`/medicines/${id}/`, 'DELETE'),
  updateStock: (id, action, quantity, notes = '', reference = '') => request(`/medicines/${id}/stock/`, 'POST', { action, quantity, notes, reference }),
  getPharmacyPrescriptions: (params = {}) => request(`/pharmacy/prescriptions/${query(params)}`),
  fulfillPrescription: (id) => request(`/pharmacy/prescriptions/${id}/fulfill/`, 'POST', {}),
  deliverPrescriptionItem: (prescriptionId, itemId) => request(`/pharmacy/prescriptions/${prescriptionId}/items/${itemId}/deliver/`, 'POST', {}),
  getHospitalDashboard: () => request('/hospital/dashboard/'),
  updateHospitalProfile: (data) => request('/hospital/profile/', 'PATCH', data),
  getHospitalDoctors: (params = {}) => request(`/hospital/doctors/${query(params)}`),
  getHospitalPatients: (params = {}) => request(`/hospital/patients/${query(params)}`),
  createHospitalPatient: (data) => request('/hospital/patients/', 'POST', data),
  getHospitalAppointments: (params = {}) => request(`/hospital/appointments/${query(params)}`),
  getHospitalPatientRecords: (id) => request(`/hospital/patients/${encodeURIComponent(id)}/records/`),
};
