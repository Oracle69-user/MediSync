import React from 'react';
import { render, screen } from '@testing-library/react';
import { NewConsultationModal } from './NewConsultationModal';
import { api } from '../api';

afterEach(() => jest.restoreAllMocks());

test('shows the cited AI history sentence in an appointment workspace', async () => {
  jest.spyOn(api, 'getPatientSummary').mockResolvedValue({
    brief_summary: {
      text: 'Past records note elevated blood pressure and HbA1c 6.6%.',
      source_references: ['lab:17'],
    },
    source_references: [{ id: 'lab:17', record_date: '2026-11-05', source_name: 'Synthetic follow-up labs' }],
    is_synthetic: true,
    requires_doctor_review: true,
  });

  render(
    <NewConsultationModal
      patient={{ id: 'PT-SUGAM-001', name: 'Sugam', age: 52, gender: 'Male' }}
      appointment={{ id: 1, appointment_id: 'APT-000001' }}
      patientHistory={{ consultations: [], prescriptions: [] }}
      onClose={jest.fn()}
      onSave={jest.fn()}
    />,
  );

  expect(await screen.findByText('Past records note elevated blood pressure and HbA1c 6.6%.')).toBeInTheDocument();
  expect(screen.getByText(/2026-11-05 · Synthetic follow-up labs/)).toBeInTheDocument();
  expect(screen.getByRole('note')).toHaveTextContent('Demo patient. Synthetic data for demonstration.');
});
