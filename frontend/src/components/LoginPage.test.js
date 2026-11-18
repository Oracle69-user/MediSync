import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { LoginPage } from './LoginPage';

test('the shared sign-in page routes hospital credentials to the hospital workspace', () => {
  const onLogin = jest.fn();
  render(<LoginPage onLogin={onLogin} onRegister={jest.fn()} />);
  fireEvent.change(screen.getByLabelText('Username'), { target: { value: 'doctor' } });
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'HospitalDemo!2026' } });
  fireEvent.click(screen.getByRole('button', { name: /Hospital Management/ }));
  expect(screen.getByRole('heading', { name: 'Sign in to Hospital Management' })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: /Sign in/ }));
  expect(onLogin).toHaveBeenCalledWith({ username: 'doctor', password: 'HospitalDemo!2026' }, 'hospital');
});
