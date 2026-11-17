import { fireEvent, render, screen, within, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import App from './App';

test('switches between the doctor, reception, and pharmacy portals', () => {
  render(<App />);

  expect(screen.getByRole('heading', { name: 'Overview' })).toBeInTheDocument();
  userEvent.click(screen.getByRole('button', { name: 'Reception' }));
  expect(screen.getByRole('heading', { name: 'Reception desk' })).toBeInTheDocument();
  expect(screen.getByText('Waiting room')).toBeInTheDocument();

  userEvent.click(screen.getByRole('button', { name: 'Pharmacy' }));
  expect(screen.getByRole('heading', { name: 'Pharmacy' })).toBeInTheDocument();
  expect(screen.getByText('Inventory')).toBeInTheDocument();
});

test('adds an appointment to the schedule', () => {
  render(<App />);

  userEvent.click(screen.getByRole('button', { name: /new appointment/i }));
  userEvent.type(screen.getByLabelText('Patient name'), 'Jamie Lee');
  fireEvent.change(screen.getByLabelText('Appointment time'), { target: { value: '14:30' } });
  userEvent.click(screen.getByRole('button', { name: /add appointment/i }));

  userEvent.click(screen.getByRole('button', { name: 'Appointments' }));
  expect(screen.getByText('Jamie Lee')).toBeInTheDocument();
});

test('filters pharmacy inventory by search', () => {
  render(<App />);

  userEvent.click(screen.getByRole('button', { name: 'Pharmacy' }));
  const search = screen.getByRole('textbox', { name: /search patients/i });
  userEvent.type(search, 'Amoxicillin');

  const inventory = screen.getByRole('table');
  expect(within(inventory).getByText('Amoxicillin')).toBeInTheDocument();
  expect(within(inventory).queryByText('Metformin')).not.toBeInTheDocument();
});

test('opens doctor assignment interface in reception portal', () => {
  render(<App />);

  userEvent.click(screen.getByRole('button', { name: 'Reception' }));
  userEvent.click(screen.getByRole('button', { name: /doctor assignment hub/i }));
  expect(screen.getByText('Doctor Assignment Hub')).toBeInTheDocument();
  expect(screen.getAllByText('Dr. Emily Morgan').length).toBeGreaterThan(0);
});

test('opens and views assigned patients in doctor portal', () => {
  render(<App />);

  expect(screen.getByRole('heading', { name: 'Overview' })).toBeInTheDocument();
  userEvent.click(screen.getByRole('button', { name: /my assigned patients/i }));
  expect(screen.getByText('Assigned Patients')).toBeInTheDocument();
});

test('opens add medication modal in pharmacy portal', () => {
  render(<App />);

  userEvent.click(screen.getByRole('button', { name: 'Pharmacy' }));
  userEvent.click(screen.getByRole('button', { name: /add medication/i }));
  expect(screen.getByRole('heading', { name: /add new medication/i })).toBeInTheDocument();
  userEvent.click(screen.getByRole('button', { name: /cancel/i }));
});

test('renders login page upon sign out and logs in as receptionist', async () => {
  render(<App />);

  // Click sign out
  const signOutBtn = screen.getByRole('button', { name: /sign out/i });
  userEvent.click(signOutBtn);

  // Expect Login Page heading
  expect(screen.getByRole('heading', { name: /sign in to your portal/i })).toBeInTheDocument();

  // Click Receptionist role tab
  userEvent.click(screen.getByRole('tab', { name: /receptionist/i }));

  // Click Quick demo access button
  userEvent.click(screen.getByRole('button', { name: /quick demo access/i }));

  // Receptionist UI rendered
  await waitFor(() => {
    expect(screen.getByRole('heading', { name: 'Reception desk' })).toBeInTheDocument();
  });
  expect(screen.getAllByText('Receptionist').length).toBeGreaterThan(0);
});
