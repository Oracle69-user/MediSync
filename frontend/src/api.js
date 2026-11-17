const API_BASE = process.env.REACT_APP_API_URL || 'http://127.0.0.1:8000/api';

let currentUser = {
  id: 1,
  role: 'doctor',
  title: 'Dr. Emily Morgan',
  specialization: 'General practitioner',
  department: 'General Medicine',
  avatar_initials: 'EM',
  avatar_tone: 'green',
};

export const setCurrentUser = (user) => {
  currentUser = user;
  if (typeof window !== 'undefined') {
    localStorage.setItem('medisync_user', JSON.stringify(user));
  }
};

export const getCurrentUser = () => {
  if (typeof window !== 'undefined') {
    const saved = localStorage.getItem('medisync_user');
    if (saved) {
      try {
        currentUser = JSON.parse(saved);
      } catch (e) {}
    }
  }
  return currentUser;
};

const getHeaders = () => {
  const user = getCurrentUser();
  return {
    'Content-Type': 'application/json',
    'X-User-Role': user.role,
    'X-User-Id': String(user.id || 1),
    'Authorization': `Bearer token-${user.username || 'dr.morgan'}`
  };
};

const handleResponse = async (res) => {
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const errorMsg = data.error || `Request failed with status ${res.status}`;
    throw new Error(errorMsg);
  }
  return data;
};

export const api = {
  // Auth & Users
  getMe: () => fetch(`${API_BASE}/auth/me/`, { headers: getHeaders() }).then(handleResponse),
  getUsers: (role) => fetch(`${API_BASE}/auth/users/${role ? `?role=${role}` : ''}`, { headers: getHeaders() }).then(handleResponse),
  getDoctors: () => fetch(`${API_BASE}/doctors/`, { headers: getHeaders() }).then(handleResponse),
  login: (credentials) => fetch(`${API_BASE}/auth/login/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(typeof credentials === 'string' ? { role: credentials } : (credentials || {}))
  }).then(handleResponse),

  // Reception
  getReceptionOverview: () => fetch(`${API_BASE}/reception/overview/`, { headers: getHeaders() }).then(handleResponse),
  getPatients: (params = {}) => {
    const q = new URLSearchParams(params).toString();
    return fetch(`${API_BASE}/patients/${q ? `?${q}` : ''}`, { headers: getHeaders() }).then(handleResponse);
  },
  getPatientDetail: (id) => fetch(`${API_BASE}/patients/${id}/`, { headers: getHeaders() }).then(handleResponse),
  createPatient: (data) => fetch(`${API_BASE}/patients/`, {
    method: 'POST',
    headers: getHeaders(),
    body: JSON.stringify(data)
  }).then(handleResponse),
  updatePatient: (id, data) => fetch(`${API_BASE}/patients/${id}/`, {
    method: 'PUT',
    headers: getHeaders(),
    body: JSON.stringify(data)
  }).then(handleResponse),
  assignDoctor: (patientId, doctorId, notes = '') => fetch(`${API_BASE}/patients/${patientId}/assign-doctor/`, {
    method: 'POST',
    headers: getHeaders(),
    body: JSON.stringify({ doctor_id: doctorId, notes })
  }).then(handleResponse),

  // Appointments
  getAppointments: (params = {}) => {
    const q = new URLSearchParams(params).toString();
    return fetch(`${API_BASE}/appointments/${q ? `?${q}` : ''}`, { headers: getHeaders() }).then(handleResponse);
  },
  createAppointment: (data) => fetch(`${API_BASE}/appointments/`, {
    method: 'POST',
    headers: getHeaders(),
    body: JSON.stringify(data)
  }).then(handleResponse),
  updateAppointmentStatus: (id, status) => fetch(`${API_BASE}/appointments/${id}/status/`, {
    method: 'PATCH',
    headers: getHeaders(),
    body: JSON.stringify({ status })
  }).then(handleResponse),

  // Doctor Portal
  getDoctorDashboard: () => fetch(`${API_BASE}/doctor/dashboard/`, { headers: getHeaders() }).then(handleResponse),
  getAssignedPatients: (q = '') => fetch(`${API_BASE}/doctor/assigned-patients/${q ? `?q=${encodeURIComponent(q)}` : ''}`, { headers: getHeaders() }).then(handleResponse),
  getPatientHistory: (patientId) => fetch(`${API_BASE}/doctor/patients/${patientId}/history/`, { headers: getHeaders() }).then(handleResponse),
  createConsultation: (data) => fetch(`${API_BASE}/doctor/consultations/`, {
    method: 'POST',
    headers: getHeaders(),
    body: JSON.stringify(data)
  }).then(handleResponse),
  getPrescriptions: (params = {}) => {
    const q = new URLSearchParams(params).toString();
    return fetch(`${API_BASE}/doctor/prescriptions/${q ? `?${q}` : ''}`, { headers: getHeaders() }).then(handleResponse);
  },

  // Pharmacy Portal
  getPharmacyDashboard: () => fetch(`${API_BASE}/pharmacy/dashboard/`, { headers: getHeaders() }).then(handleResponse),
  getMedicines: (params = {}) => {
    const q = new URLSearchParams(params).toString();
    return fetch(`${API_BASE}/medicines/${q ? `?${q}` : ''}`, { headers: getHeaders() }).then(handleResponse);
  },
  createMedicine: (data) => fetch(`${API_BASE}/medicines/`, {
    method: 'POST',
    headers: getHeaders(),
    body: JSON.stringify(data)
  }).then(handleResponse),
  updateMedicine: (id, data) => fetch(`${API_BASE}/medicines/${id}/`, {
    method: 'PUT',
    headers: getHeaders(),
    body: JSON.stringify(data)
  }).then(handleResponse),
  deleteMedicine: (id) => fetch(`${API_BASE}/medicines/${id}/`, {
    method: 'DELETE',
    headers: getHeaders()
  }).then(handleResponse),
  updateStock: (id, action, quantity, notes = '', reference = '') => fetch(`${API_BASE}/medicines/${id}/stock/`, {
    method: 'POST',
    headers: getHeaders(),
    body: JSON.stringify({ action, quantity, notes, reference })
  }).then(handleResponse),
  getPharmacyPrescriptions: (params = {}) => {
    const q = new URLSearchParams(params).toString();
    return fetch(`${API_BASE}/pharmacy/prescriptions/${q ? `?${q}` : ''}`, { headers: getHeaders() }).then(handleResponse);
  },
  fulfillPrescription: (id) => fetch(`${API_BASE}/pharmacy/prescriptions/${id}/fulfill/`, {
    method: 'POST',
    headers: getHeaders()
  }).then(handleResponse),
};
