const API_BASE = process.env.REACT_APP_API_URL || '/api';
const HOSPITAL_API_BASE = process.env.REACT_APP_HOSPITAL_API_URL || 'http://127.0.0.1:8001/api';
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
    error.payload = payload;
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
  loginHospital: async (credentials) => {
    const response = await fetch(`${HOSPITAL_API_BASE}/auth/login/`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(credentials),
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail || 'Hospital Management sign-in failed. Check the account and password.');
    return payload;
  },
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
  getPatientSummary: async (patientId) => {
    const result = await request('/records/summary/', 'POST', { patient_id: patientId });
    return { ...(result.summary || {}), source_references: result.sources || result.summary?.source_references || [] };
  },
  openReportDocument: async (url) => {
    const response = await fetch(`${API_BASE}${url}`, { headers: { ...(sessionStorage.getItem(ACCESS_KEY) ? { Authorization: `Bearer ${sessionStorage.getItem(ACCESS_KEY)}` } : {}) } });
    if (!response.ok) throw new Error(`Could not open report (${response.status}).`);
    const blob = await response.blob();
    window.open(URL.createObjectURL(blob), '_blank', 'noopener,noreferrer');
  },
  getPrescriptions: (params = {}) => request(`/doctor/prescriptions/${query(params)}`),
  getPharmacyDashboard: () => request('/pharmacy/dashboard/'),
  getPharmacyCommerce: () => request('/pharmacy/commerce/'),
  checkoutPharmacy: (data) => request('/pharmacy/checkout/', 'POST', data),
  importStock: async (file) => {
    const form = new FormData();
    form.append('file', file);
    const send = () => fetch(`${API_BASE}/pharmacy/import/`, {
      method: 'POST',
      headers: sessionStorage.getItem(ACCESS_KEY) ? { Authorization: `Bearer ${sessionStorage.getItem(ACCESS_KEY)}` } : {},
      body: form,
    });
    let response = await send();
    if (response.status === 401 && sessionStorage.getItem(REFRESH_KEY)) {
      const refreshResponse = await fetch(`${API_BASE}/auth/refresh/`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh: sessionStorage.getItem(REFRESH_KEY) }),
      });
      if (refreshResponse.ok) {
        const tokens = await refreshResponse.json();
        sessionStorage.setItem(ACCESS_KEY, tokens.access);
        if (tokens.refresh) sessionStorage.setItem(REFRESH_KEY, tokens.refresh);
        response = await send();
      }
    }
    return parseResponse(response);
  },
  getMedicines: (params = {}) => request(`/medicines/${query(params)}`),
  getPOSInventory: async () => {
    const payload = await request('/pharmacy/pos-inventory/');
    const rows = Array.isArray(payload) ? payload : (payload.results || payload.items || payload.medicines || []);
    return rows.map((m) => ({ ...m, id: m.id ?? m.medicine_id, name: m.name ?? m.medicineName, detail: m.detail ?? m.genericName ?? '', category: m.category ?? '', batch_number: m.batch_number ?? m.batchNumber ?? '', unit_price: Number(m.unit_price ?? m.sellingPrice ?? 0), stock: Number(m.stock ?? m.quantity ?? 0) })).filter((m) => m.id != null && m.stock > 0);
  },
  getPharmacyCustomers: () => request('/pharmacy/customers/'),
  createMedicine: (data) => request('/medicines/', 'POST', data),
  updateMedicine: (id, data) => request(`/medicines/${id}/`, 'PUT', data),
  deleteMedicine: (id) => request(`/medicines/${id}/`, 'DELETE'),
  updateStock: (id, action, quantity, notes = '', reference = '') => request(`/medicines/${id}/stock/`, 'POST', { action, quantity, notes, reference }),
  getPharmacyPrescriptions: (params = {}) => request(`/pharmacy/prescriptions/${query(params)}`),
  fulfillPrescription: (id) => request(`/pharmacy/prescriptions/${id}/fulfill/`, 'POST', {}),
  deliverPrescriptionItem: (prescriptionId, itemId) => request(`/pharmacy/prescriptions/${prescriptionId}/items/${itemId}/deliver/`, 'POST', {}),
  // Batch management
  getBatches: (params = {}) => request(`/pharmacy/batches/${query(params)}`),
  receiveBatch: (data) => request('/pharmacy/batches/', 'POST', data),
  updateBatch: (id, data) => request(`/pharmacy/batches/${id}/`, 'PATCH', data),
  // Suppliers
  getSuppliers: (params = {}) => request(`/pharmacy/suppliers/${query(params)}`),
  createSupplier: (data) => request('/pharmacy/suppliers/', 'POST', data),
  updateSupplier: (id, data) => request(`/pharmacy/suppliers/${id}/`, 'PATCH', data),
  // Inventory Alerts
  getInventoryAlerts: (params = {}) => request(`/pharmacy/alerts/${query(params)}`),
  resolveAlert: (id) => request(`/pharmacy/alerts/${id}/resolve/`, 'POST', {}),
  runInventoryScan: () => request('/pharmacy/scan/', 'POST', {}),
  // Stock transactions
  getStockTransactions: (params = {}) => request(`/pharmacy/transactions/${query(params)}`),
  // Reorder rules
  getReorderRules: () => request('/pharmacy/reorder-rules/'),
  createReorderRule: (data) => request('/pharmacy/reorder-rules/', 'POST', data),
  getHospitalDashboard: () => request('/hospital/dashboard/'),
  updateHospitalProfile: (data) => request('/hospital/profile/', 'PATCH', data),
  getHospitalDoctors: (params = {}) => request(`/hospital/doctors/${query(params)}`),
  getHospitalPatients: (params = {}) => request(`/hospital/patients/${query(params)}`),
  createHospitalPatient: (data) => request('/hospital/patients/', 'POST', data),
  getHospitalAppointments: (params = {}) => request(`/hospital/appointments/${query(params)}`),
  getHospitalPatientRecords: (id) => request(`/hospital/patients/${encodeURIComponent(id)}/records/`),
};
