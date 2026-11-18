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
  const sessionPrescriptions = [];
  const hospitalPatients = [{ id: 'PT-H1', name: 'Taylor Reed', age: 41, gender: 'Other', condition: 'Follow-up', initials: 'TR', tone: 'green', assigned_doctor: doctor, lastVisit: '2026-11-01' }];
  const medicines = [{ id: 3, name: 'Amoxicillin', detail: '500mg · Capsules', category: 'Antibiotics', stock: 20, min_threshold: 5, price: '$12.50', unit_price: 12.5, status: 'In stock', expiry_date: '2027-05-20' }];
  let authenticatedUser = user;
  global.fetch = jest.fn(async (url, options = {}) => {
    const path = String(url).replace(/^(?:https?:\/\/[^/]+)?\/api/, '');
    const data = typeof options.body === 'string' ? JSON.parse(options.body) : {};
    let result = {};
    let status = 200;
    if (path === '/auth/login/') { authenticatedUser = user; result = { token: 'access-test', access: 'access-test', refresh: 'refresh-test', user }; }
    else if (path === '/auth/register/') { authenticatedUser = { ...user, role: 'patient', patient_id: 'PT-SELF', title: data.name }; result = { token: 'access-test', refresh: 'refresh-test', user: authenticatedUser }; }
    else if (path === '/auth/me/') result = authenticatedUser;
    else if (path.startsWith('/auth/refresh/')) result = { access: 'access-test' };
    else if (path.startsWith('/patients/') && path.includes('/consents/')) result = [];
    else if (path.startsWith('/doctor/patients/') && path.endsWith('/sessions/') && options.method === 'GET') result = { patient_id: 'PT-1', status: 'Pending' };
    else if (path.startsWith('/doctor/patients/') && path.endsWith('/sessions/') && options.method === 'POST') result = { id: 81, patient_id: 'PT-1', doctor_id: 11, started_at: new Date().toISOString() };
    else if (path.startsWith('/doctor/patients/') && path.endsWith('/records/')) result = { session: { id: 81 }, patient: { id: 'PT-1', name: 'Jamie Lee', age: 30, gender: 'Other', condition: 'Checkup', assigned_doctor: doctor, lastVisit: 'Nov 17, 2026' }, consultations: [], prescriptions: sessionPrescriptions, reports: [] };
    else if (path.startsWith('/doctor/patients/') && path.endsWith('/history/')) result = { patient: {}, consultations: [], prescriptions: [], appointments: [] };
    else if (path.startsWith('/doctor/sessions/') && path.endsWith('/end/')) result = { id: 81, ended_at: new Date().toISOString() };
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
    else if (path === '/doctor/prescriptions/' && options.method === 'POST') { result = { id: 88, prescription_number: 'RX-TEST', status: 'Pending', doctor_id: 11, doctor_name: 'Dr. Test', items: data.items.map((item) => ({ id: 1, medicine_id: item.medicine_id, medicine_name: item.medicine_name || medicines.find((medicine) => medicine.id === item.medicine_id)?.name, dosage: item.dosage, frequency: item.frequency, duration: item.duration, lifecycle_status: 'Active', quantity_prescribed: item.quantity })) }; sessionPrescriptions.unshift(result); status = 201; }
    else if (path === '/reception/overview/') result = { total_patients: 1, checked_in: 0, waiting: 0, completed: 0, scheduled_today: 0 };
    else if (path === '/pharmacy/pos-inventory/') result = medicines
    else if (path === '/pharmacy/customers/') result = []
    else if (path === '/pharmacy/checkout/' && options.method === 'POST') { const medicine = medicines.find((row) => row.id === data.items[0].medicine_id); const quantity = Number(data.items[0].quantity); const subtotal = medicine.unit_price * quantity; const discount = Number(data.discount || 0); const tax = Number(((subtotal - discount) * Number(data.tax_rate || 0) / 100).toFixed(2)); medicine.stock -= quantity; result = { bill_number: 'MS-TEST-31', created_at: '2026-11-18T10:00:00Z', customer: 'Walk-in customer', payment_method: data.payment_method, status: data.payment_method === 'Credit/Due' ? 'Pending' : 'Paid', subtotal, discount, tax, total: subtotal - discount + tax, items: [{ name: medicine.name, quantity, line_total: medicine.unit_price * quantity }] }; status = 201; }
    else if (path === '/pharmacy/dashboard/') result = { total_medicines: 1, available_stock: 20, low_stock_count: 0, out_of_stock_count: 0, expired_count: 0, pending_prescriptions: 0, dispensed_today: 0, recent_transactions: [] };
    else if (path === '/pharmacy/sales/' && options.method === 'POST') { const medicine = medicines.find((row) => row.id === data.items[0].medicine_id); medicine.stock -= data.items[0].quantity; result = { id: 31, reference: 'POS-TEST-31', subtotal: 25, discount: Number(data.discount || 0), total: 25 - Number(data.discount || 0), customer_name: data.customer_name || '', cashier: 'Sam Test', created_at: '2026-11-18T10:00:00Z', items: [{ medicine_id: 3, name: 'Amoxicillin', quantity: Number(data.items?.[0]?.quantity || 1), unit_price: 12.5 }] }; status = 201; }
    else if (path === '/pharmacy/import/' && options.method === 'POST') { result = { created: 1, updated: 0, errors: [] }; }
    else if (path === '/pharmacy/purchases/') result = [];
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
  await userEvent.click(screen.getByRole('button', { name: /sign in/i }));
  expect(await screen.findByText('Invalid username or password.')).toBeInTheDocument();
  expect(sessionStorage.getItem('medisync_access')).toBeNull();
});

test('doctor workspace loads server data and only shows doctor routes', async () => {
  mockApi(doctor);
  render(<App />);
  await userEvent.clear(screen.getByLabelText('Username'));
  await userEvent.type(screen.getByLabelText('Username'), 'doctor.test');
  await userEvent.type(screen.getByLabelText('Password'), 'safe-password');
  await userEvent.click(screen.getByRole('button', { name: /sign in/i }));
  expect(await screen.findByRole('heading', { name: 'Overview' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Patients' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Prescriptions' })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Reception' })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Reports' })).not.toBeInTheDocument();
  expect(sessionStorage.getItem('medisync_access')).toBe('access-test');
});

test('patient details and database prescriptions are session-scoped', async () => {
  signInAs(doctor);
  render(<App />);
  await screen.findByRole('heading', { name: 'Overview' });
  await userEvent.click(screen.getByRole('button', { name: 'Patients' }));
  expect(await screen.findByRole('heading', { name: /patient directory/i })).toBeInTheDocument();
  expect(screen.getAllByText('Jamie Lee').length).toBeGreaterThan(0);
  expect(screen.queryByText('PT-1')).not.toBeInTheDocument();
  expect(screen.queryByText('Checkup')).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: /start session/i }));
  expect(await screen.findByText('PT-1')).toBeInTheDocument();
  expect(screen.getByText('Checkup')).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: /add medication/i }));
  await userEvent.click(screen.getByRole('menuitem', { name: /new prescription/i }));
  await userEvent.type(screen.getByLabelText('Medicine name'), 'Custom medication');
  await userEvent.type(screen.getByPlaceholderText('e.g. Twice daily'), 'Once daily');
  await userEvent.click(screen.getByRole('button', { name: 'Save prescription' }));
  expect(await screen.findByText('Prescription saved to the patient record. Authorized doctors will see the updated medications.')).toBeInTheDocument();
  expect(global.fetch).toHaveBeenCalledWith(expect.stringContaining('/doctor/prescriptions/'), expect.objectContaining({ method: 'POST' }));
  expect(screen.getByText('Custom medication')).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: /end session/i }));
  expect((await screen.findAllByText(/session ended at/i)).length).toBeGreaterThan(0);
  expect(screen.queryByText('PT-1')).not.toBeInTheDocument();
  expect(screen.queryByText('Checkup')).not.toBeInTheDocument();
  expect(screen.queryByText('Custom medication')).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /new prescription/i })).not.toBeInTheDocument();
  expect(await screen.findByRole('button', { name: /start new session/i })).toBeInTheDocument();
  expect(screen.getAllByText('Jamie Lee').length).toBeGreaterThan(0);
});

test('appointment creation uses a registered patient and reloads persisted API data', async () => {
  const server = signInAs(doctor);
  render(<App />);
  await screen.findByRole('heading', { name: 'Overview' });
  await userEvent.click(screen.getByRole('button', { name: /new appointment/i }));
  await userEvent.selectOptions(screen.getByLabelText('Patient'), 'PT-1');
  fireEvent.change(screen.getByLabelText('Appointment date'), { target: { value: '2026-11-18' } });
  fireEvent.change(screen.getByLabelText('Appointment time'), { target: { value: '14:30' } });
  await userEvent.click(screen.getByRole('button', { name: /book appointment/i }));
  await waitFor(() => expect(global.fetch).toHaveBeenCalledWith(expect.stringContaining('/appointments/'), expect.objectContaining({ method: 'POST' })));
  await waitFor(() => expect(server.appointments).toHaveLength(1));
  await userEvent.click(screen.getByRole('button', { name: 'Incoming Appointments' }));
  expect((await screen.findAllByRole('heading', { name: /incoming appointments/i })).length).toBeGreaterThan(0);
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
  await userEvent.selectOptions(screen.getByLabelText('Assigned doctor *'), '11');
  await userEvent.click(screen.getByRole('button', { name: /register patient/i }));
  await waitFor(() => expect(global.fetch).toHaveBeenCalledWith(expect.stringContaining('/patients/'), expect.objectContaining({ method: 'POST', body: expect.stringContaining('\"doctor_id\":\"11\"') })));
});

test('pharmacy inventory and checkout persist through the live API workflow', async () => {
  const server = signInAs(pharmacist);
  render(<App />);
  await screen.findByRole('heading', { name: 'Dashboard' });
  expect(screen.queryByRole('button', { name: 'IMS' })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Inventory' }));
  const inventory = await screen.findByRole('table');
  expect(within(inventory).getByText('Amoxicillin')).toBeInTheDocument();
  expect(within(inventory).queryByText('Metformin')).not.toBeInTheDocument();

  await userEvent.click(screen.getByRole('button', { name: 'POS' }));
  expect(await screen.findByRole('heading', { name: 'Sales orders & billing' })).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'New sale' }));
  expect(await screen.findByRole('heading', { name: 'New sale' })).toBeInTheDocument();
  await userEvent.click(await screen.findByRole('button', { name: 'Add Amoxicillin' }));
  await userEvent.clear(screen.getByLabelText('Quantity of Amoxicillin'));
  await userEvent.type(screen.getByLabelText('Quantity of Amoxicillin'), '2');
  await userEvent.clear(screen.getByLabelText('Tax percentage'));
  await userEvent.type(screen.getByLabelText('Tax percentage'), '13');
  await userEvent.click(screen.getByRole('button', { name: 'Complete sale and create bill' }));
  expect(await screen.findByText('MS-TEST-31')).toBeInTheDocument();
  expect(screen.getByText('Rs. 28.25')).toBeInTheDocument();
  expect(server.medicines[0].stock).toBe(18);
  expect(global.fetch).toHaveBeenCalledWith(expect.stringContaining('/pharmacy/checkout/'), expect.objectContaining({ method: 'POST', body: expect.stringContaining('"quantity":2') }));
  expect(global.fetch).toHaveBeenCalledWith(expect.stringContaining('/pharmacy/checkout/'), expect.objectContaining({ body: expect.stringContaining('"tax_rate":13') }));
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
  await userEvent.type(screen.getByLabelText('Username'), 'suju');
  await userEvent.type(screen.getByLabelText('Password'), 'test123');
  await userEvent.click(screen.getByRole('button', { name: /sign in/i }));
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
  expect(screen.queryByRole('heading', { name: 'Reports' })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Close patient records' }));
  await userEvent.click(screen.getByRole('button', { name: 'Profile & settings' }));
  await userEvent.clear(screen.getByLabelText('Organization name'));
  await userEvent.type(screen.getByLabelText('Organization name'), 'Suju General Hospital');
  await userEvent.click(screen.getByRole('button', { name: 'Save profile' }));
  expect(await screen.findByText('Hospital profile saved.')).toBeInTheDocument();
  expect(global.fetch).toHaveBeenCalledWith(expect.stringContaining('/hospital/profile/'), expect.objectContaining({ method: 'PATCH' }));
});

test('doctor starts an appointment and completes the consultation with a prescription', async () => {
  const server = signInAs(doctor);
  server.appointments.push({ id: 51, appointment_id: 'APT-000051', patient: 'Jamie Lee', patient_id: 'PT-1', initials: 'JL', tone: 'green', time: '10:00 AM', date: '2026-11-17', status: 'Scheduled', detail: 'Follow-up' });
  render(<App />);
  await screen.findByRole('heading', { name: 'Overview' });
  await userEvent.click(screen.getByRole('button', { name: 'Incoming Appointments' }));
  await userEvent.click(screen.getByRole('button', { name: 'Accept appointment' }));
  await waitFor(() => expect(server.appointments[0].status).toBe('Confirmed'));
  await userEvent.click(screen.getByRole('button', { name: 'Start Appointment' }));
  await waitFor(() => expect(server.appointments[0].status).toBe('In Progress'));
  await userEvent.clear(screen.getByLabelText('Primary Diagnosis *'));
  await userEvent.type(screen.getByLabelText('Primary Diagnosis *'), 'Acute sinusitis');
  await userEvent.click(screen.getByRole('button', { name: /add medication/i }));
  await userEvent.type(screen.getByLabelText('Medicine name'), 'Amoxicillin');
  await userEvent.click(screen.getByRole('button', { name: /complete appointment/i }));
  await waitFor(() => expect(global.fetch).toHaveBeenCalledWith(expect.stringContaining('/doctor/consultations/'), expect.objectContaining({ method: 'POST' })));
  expect(await screen.findByText(/appointment completed and consultation saved/i)).toBeInTheDocument();
});
