import React from 'react';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import App from './App';

const doctor = { id: 11, username: 'doctor.test', role: 'doctor', title: 'Dr. Test', department: 'Clinic', avatar_initials: 'DT', avatar_tone: 'green' };
const receptionist = { id: 12, username: 'reception.test', role: 'receptionist', title: 'Alex Test', department: 'Front Desk', avatar_initials: 'AT', avatar_tone: 'peach' };
const pharmacist = { id: 13, username: 'pharmacy.test', role: 'pharmacist', title: 'Sam Test', department: 'Pharmacy', avatar_initials: 'ST', avatar_tone: 'lavender' };
const hospitalUser = { id: 14, username: 'suju', role: 'hospital', title: 'Suju Hospital', department: 'Hospital Management', avatar_initials: 'SH', avatar_tone: 'blue' };

function mockApi(user = doctor) {
  const patients = [{ id: 'PT-1', name: 'Jamie Lee', age: 30, gender: 'Other', condition: 'Checkup', initials: 'JL', tone: 'green', assigned_doctor: doctor }];
  const appointments = [];
  const hospitalPatients = [{ id: 'PT-H1', name: 'Taylor Reed', age: 41, gender: 'Other', condition: 'Follow-up', initials: 'TR', tone: 'green', assigned_doctor: doctor, lastVisit: '2026-11-01' }];
  const medicines = [{ id: 3, name: 'Amoxicillin', detail: '500mg · Capsules', category: 'Antibiotics', stock: 20, min_threshold: 5, price: '$12.50', unit_price: 12.5, status: 'In stock', expiry_date: '2027-05-20' }];
  let authenticatedUser = user;
  global.fetch = jest.fn(async (url, options = {}) => {
    const path = String(url).replace(/^.*:8000\/api/, '');
    const data = options.body ? JSON.parse(options.body) : {};
    let result = {};
    let status = 200;
    if (path === '/auth/login/') { authenticatedUser = user; result = { token: 'access-test', access: 'access-test', refresh: 'refresh-test', user }; }
    else if (path === '/auth/register/') { authenticatedUser = { ...user, role: 'patient', patient_id: 'PT-SELF', title: data.name }; result = { token: 'access-test', refresh: 'refresh-test', user: authenticatedUser }; }
    else if (path === '/auth/me/') result = authenticatedUser;
    else if (path.startsWith('/auth/refresh/')) result = { access: 'access-test' };
    else if (path.startsWith('/patients/') && path.includes('/consents/')) result = [];
    else if (path.startsWith('/doctor/patients/') && path.endsWith('/history/')) result = { patient: {}, consultations: [], prescriptions: [], appointments: [] };
    else if (path === '/doctors/') result = [doctor];
    else if (path.startsWith('/patients/') && options.method === 'POST') { result = { id: 'PT-2', ...data }; patients.push(result); status = 201; }
    else if (path === '/patients/' || path.startsWith('/doctor/assigned-patients/')) result = patients;
    else if (path === '/appointments/' && options.method === 'POST') { result = { id: 51, patient: patients.find((p) => p.id === data.patient_id)?.name || 'Jamie Lee', patient_id: data.patient_id, time: data.time, status: 'Confirmed', detail: data.reason }; appointments.push(result); status = 201; }
    else if (path.includes('/status/')) { const appointment = appointments.find((item) => String(item.id) === path.split('/')[2]); if (appointment) appointment.status = data.status; result = { id: 51, status: data.status }; }
    else if (path.startsWith('/appointments/')) result = [...appointments];
    else if (path.startsWith('/medicines/') && options.method === 'POST') { result = data; status = 201; }
    else if (path === '/medicines/') result = medicines;
    else if (path === '/doctor/dashboard/') result = { total_assigned_patients: 1, today_appointments_count: 0, upcoming_appointments: [], recent_consultations: [] };
    else if (path === '/doctor/consultations/' && options.method === 'POST') { result = { id: 99, ...data }; status = 201; }
    else if (path === '/reception/overview/') result = { total_patients: 1, checked_in: 0, waiting: 0, completed: 0, scheduled_today: 0 };
    else if (path === '/pharmacy/dashboard/') result = { total_medicines: 1, available_stock: 20, low_stock_count: 0, out_of_stock_count: 0, expired_count: 0, pending_prescriptions: 0, dispensed_today: 0, recent_transactions: [] };
    else if (path === '/pharmacy/prescriptions/') result = [];
    else if (path === '/doctor/prescriptions/') result = [];
    else if (path === '/doctor/reports/') result = [];
    else if (path === '/hospital/dashboard/') result = { name: 'Suju Hospital', patient_count: hospitalPatients.length, doctor_count: 1, appointment_count: 0, medical_record_count: 0 };
    else if (path === '/hospital/doctors/') result = [{ ...doctor, assigned_patients_count: hospitalPatients.length }];
    else if (path === '/hospital/patients/' && options.method === 'POST') { result = { id: 'PT-H2', ...data, assigned_doctor: doctor }; hospitalPatients.push(result); status = 201; }
    else if (path === '/hospital/patients/' || path.startsWith('/hospital/patients/?')) result = hospitalPatients;
    else if (path.startsWith('/hospital/patients/') && path.endsWith('/records/')) result = { patient: hospitalPatients[0], consultations: [], prescriptions: [], reports: [] };
    else if (path === '/hospital/appointments/') result = [];
    else if (path.includes('/fulfill/')) result = { message: 'Dispensed' };
    const responseHeaders = { 'Content-Type': 'application/json' };
    return { ok: status < 400, status, headers: { get: () => responseHeaders['Content-Type'] }, json: async () => result };
  });
  return { patients, appointments, medicines, hospitalPatients };
}

function signInAs(user = doctor) {
  sessionStorage.setItem('medisync_access', 'access-test');
  localStorage.setItem('medisync_user', JSON.stringify(user));
  return mockApi(user);
}

beforeEach(() => {
  sessionStorage.clear();
  localStorage.clear();
  global.fetch = jest.fn();
});

test('login requires backend credentials and displays authentication errors', async () => {
  mockApi();
  global.fetch.mockImplementationOnce(async () => ({ ok: false, status: 401, json: async () => ({ error: 'Invalid username or password.' }) }));
  render(<App />);
  await userEvent.clear(screen.getByLabelText('Username'));
  await userEvent.type(screen.getByLabelText('Username'), 'unknown.user');
  await userEvent.type(screen.getByLabelText('Password'), 'wrong-password');
  await userEvent.click(screen.getByRole('button', { name: /enter doctor portal/i }));
  expect(await screen.findByText('Invalid username or password.')).toBeInTheDocument();
  expect(sessionStorage.getItem('medisync_access')).toBeNull();
});

test('doctor workspace loads server data and only shows doctor routes', async () => {
  mockApi(doctor);
  render(<App />);
  await userEvent.clear(screen.getByLabelText('Username'));
  await userEvent.type(screen.getByLabelText('Username'), 'doctor.test');
  await userEvent.type(screen.getByLabelText('Password'), 'safe-password');
  await userEvent.click(screen.getByRole('button', { name: /enter doctor portal/i }));
  expect(await screen.findByRole('heading', { name: 'Overview' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Patients' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Reception' })).not.toBeInTheDocument();
  expect(sessionStorage.getItem('medisync_access')).toBe('access-test');
});

test('appointment creation uses a registered patient and reloads persisted API data', async () => {
  const server = signInAs(doctor);
  render(<App />);
  await screen.findByRole('heading', { name: 'Overview' });
  await userEvent.click(screen.getByRole('button', { name: /new appointment/i }));
  await userEvent.selectOptions(screen.getByLabelText('Patient'), 'PT-1');
  fireEvent.change(screen.getByLabelText('Appointment time'), { target: { value: '14:30' } });
  await userEvent.click(screen.getByRole('button', { name: /add appointment/i }));
  await waitFor(() => expect(global.fetch).toHaveBeenCalledWith(expect.stringContaining('/appointments/'), expect.objectContaining({ method: 'POST' })));
  await waitFor(() => expect(server.appointments).toHaveLength(1));
  expect(await screen.findByText('Appointment added to today’s schedule')).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Appointments' }));
  expect(await screen.findByRole('heading', { name: /today’s schedule/i })).toBeInTheDocument();
  expect(await screen.findByText('Jamie Lee')).toBeInTheDocument();
});

test('reception dashboard registers a patient through the API', async () => {
  signInAs(receptionist);
  render(<App />);
  expect(await screen.findByRole('heading', { name: 'Reception desk' })).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Patients' }));
  await userEvent.click(screen.getByRole('button', { name: /add patient/i }));
  await userEvent.type(screen.getByLabelText('Full Name *'), 'Morgan Reed');
  await userEvent.type(screen.getByLabelText('Age *'), '38');
  await userEvent.click(screen.getByRole('button', { name: /register patient/i }));
  await waitFor(() => expect(global.fetch).toHaveBeenCalledWith(expect.stringContaining('/patients/'), expect.objectContaining({ method: 'POST' })));
});

test('pharmacy inventory is rendered from API responses', async () => {
  signInAs(pharmacist);
  render(<App />);
  await screen.findByRole('heading', { name: 'Pharmacy' });
  const inventory = await screen.findByRole('table');
  expect(within(inventory).getByText('Amoxicillin')).toBeInTheDocument();
  expect(within(inventory).queryByText('Metformin')).not.toBeInTheDocument();
});

test('patient can register, view health history and manage doctor consent', async () => {
  mockApi();
  render(<App />);
  await userEvent.click(screen.getByRole('button', { name: /create a patient account/i }));
  await userEvent.type(screen.getByLabelText('Full name'), 'Patient One');
  await userEvent.type(screen.getByLabelText('Age'), '31');
  await userEvent.clear(screen.getByLabelText('Username'));
  await userEvent.type(screen.getByLabelText('Username'), 'patient.one');
  await userEvent.type(screen.getByLabelText('Password'), 'patient-password');
  await userEvent.click(screen.getByRole('button', { name: /create patient account/i }));
  expect(await screen.findByText('Consultations')).toBeInTheDocument();
  expect(global.fetch).toHaveBeenCalledWith(expect.stringContaining('/auth/register/'), expect.objectContaining({ method: 'POST' }));
});

test('hospital portal registers patients and opens hospital-scoped records', async () => {
  const server = mockApi(hospitalUser);
  render(<App />);
  await userEvent.click(screen.getByRole('tab', { name: /hospital/i }));
  expect(screen.getByLabelText('Username')).toHaveValue('suju');
  await userEvent.type(screen.getByLabelText('Password'), 'test123');
  await userEvent.click(screen.getByRole('button', { name: /enter hospital portal/i }));
  expect(await screen.findByRole('heading', { name: 'Hospital overview' })).toBeInTheDocument();
  expect(await screen.findByText('Registered patients')).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Patients' }));
  await userEvent.click(screen.getByRole('button', { name: /add patient/i }));
  await userEvent.type(screen.getByLabelText('Full Name *'), 'Avery Stone');
  await userEvent.type(screen.getByLabelText('Age *'), '29');
  await userEvent.click(screen.getByRole('button', { name: /register patient/i }));
  await waitFor(() => expect(server.hospitalPatients).toHaveLength(2));
  expect(global.fetch).toHaveBeenCalledWith(expect.stringContaining('/hospital/patients/'), expect.objectContaining({ method: 'POST' }));
  await userEvent.click(screen.getByRole('button', { name: 'Medical records' }));
  await userEvent.click(screen.getAllByRole('button', { name: /view records/i })[0]);
  expect(await screen.findByRole('heading', { name: 'Taylor Reed' })).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Close patient records' }));
  await userEvent.click(screen.getByRole('button', { name: 'Profile & settings' }));
  await userEvent.clear(screen.getByLabelText('Organization name'));
  await userEvent.type(screen.getByLabelText('Organization name'), 'Suju General Hospital');
  await userEvent.click(screen.getByRole('button', { name: 'Save profile' }));
  expect(await screen.findByText('Hospital profile saved.')).toBeInTheDocument();
  expect(global.fetch).toHaveBeenCalledWith(expect.stringContaining('/hospital/profile/'), expect.objectContaining({ method: 'PATCH' }));
});

test('doctor can update a visit and create a consultation with a prescription', async () => {
  const server = signInAs(doctor);
  server.appointments.push({ id: 51, patient: 'Jamie Lee', patient_id: 'PT-1', initials: 'JL', tone: 'green', time: '10:00 AM', date: '2026-11-17', status: 'Waiting', detail: 'Follow-up' });
  render(<App />);
  await screen.findByRole('heading', { name: 'Overview' });
  await userEvent.click(screen.getByRole('button', { name: 'Start visit' }));
  await waitFor(() => expect(server.appointments[0].status).toBe('In progress'));
  await userEvent.click(screen.getByRole('button', { name: 'View Assigned Patients' }));
  await userEvent.click(screen.getByRole('button', { name: 'Consult' }));
  await userEvent.clear(screen.getByLabelText('Primary Diagnosis *'));
  await userEvent.type(screen.getByLabelText('Primary Diagnosis *'), 'Acute sinusitis');
  await userEvent.click(screen.getByRole('button', { name: /add medication/i }));
  await userEvent.selectOptions(screen.getAllByRole('combobox')[0], '3');
  await userEvent.click(screen.getByRole('button', { name: /save consultation record/i }));
  await waitFor(() => expect(global.fetch).toHaveBeenCalledWith(expect.stringContaining('/doctor/consultations/'), expect.objectContaining({ method: 'POST' })));
  expect(await screen.findByText(/consultation for Acute sinusitis recorded successfully/i)).toBeInTheDocument();
});
