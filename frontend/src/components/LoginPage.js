import React, { useState } from 'react';
import { Icon } from './common';

export function LoginPage({ onLogin, onRegister }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [registerMode, setRegisterMode] = useState(false);
  const [patientName, setPatientName] = useState('');
  const [patientAge, setPatientAge] = useState('');
  const [patientGender, setPatientGender] = useState('Other');
  const [workspace, setWorkspace] = useState('core');

  const executeLogin = async (event) => {
    event.preventDefault();
    setLoading(true);
    setError('');
    try {
      await onLogin({ username, password }, workspace);
    } catch (err) {
      setError(err.message || 'Authentication failed. Please verify your credentials.');
      setLoading(false);
    }
  };

  const executeRegister = async (event) => {
    event.preventDefault();
    setLoading(true);
    setError('');
    try {
      await onRegister({ username, password, name: patientName, age: Number(patientAge), gender: patientGender });
    } catch (err) {
      setError(err.message || 'Unable to create your account.');
      setLoading(false);
    }
  };

  return (
    <div className="login-page-wrap">
      <div className="login-card">
        <div className="login-header">
          <div className="brand">
            <span className="brand-mark"><span /><i /></span>
            <span className="brand-name">medi<span>sync</span><small>HEALTHCARE, IN HARMONY</small></span>
          </div>
          <h2>{registerMode ? 'Create a patient account' : workspace === 'hospital' ? 'Sign in to Hospital Management' : 'Sign in to MediSync'}</h2>
          <p>{registerMode ? 'Create a secure account to review your records and manage doctor access.' : 'Choose a workspace, then sign in with its account.'}</p>
        </div>

        {!registerMode && <div className="login-workspace-picker" role="group" aria-label="Choose a workspace">
          <button type="button" aria-pressed={workspace === 'core'} className={workspace === 'core' ? 'active' : ''} onClick={() => setWorkspace('core')}>
            <strong>MediSync</strong><small>Doctor · Reception · Pharmacy · Patient</small>
          </button>
          <button type="button" aria-pressed={workspace === 'hospital'} className={workspace === 'hospital' ? 'active' : ''} onClick={() => { setWorkspace('hospital'); setError(''); }}>
            <strong>Hospital Management</strong><small>Admin · Nursing · Laboratory · Billing</small>
          </button>
        </div>}

        {error && <div role="alert" className="login-error">{error}</div>}
        {!registerMode && workspace === 'core' && /invalid username or password/i.test(error) && (
          <button type="button" className="text-button login-workspace-hint" onClick={() => { setWorkspace('hospital'); setError(''); }}>
            Trying the Hospital Management admin? Switch to its sign-in here.
          </button>
        )}

        <form className="login-form" onSubmit={registerMode ? executeRegister : executeLogin}>
          {registerMode && <label>Full name<input value={patientName} onChange={(e) => setPatientName(e.target.value)} required autoComplete="name" /></label>}
          {registerMode && <div className="form-row"><label>Age<input type="number" min="1" max="130" value={patientAge} onChange={(e) => setPatientAge(e.target.value)} required /></label><label>Gender<select value={patientGender} onChange={(e) => setPatientGender(e.target.value)}><option>Other</option><option>Female</option><option>Male</option></select></label></div>}
          <label>Username<input type="text" value={username} onChange={(e) => setUsername(e.target.value)} placeholder="Enter your username" autoComplete="username" required /></label>
          <label>Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder={registerMode ? 'At least 10 characters' : 'Enter your password'} autoComplete={registerMode ? 'new-password' : 'current-password'} minLength={registerMode ? 10 : undefined} required /></label>
          <button type="submit" className="login-submit-btn" disabled={loading}>
            {loading ? (registerMode ? 'Creating account...' : 'Authenticating...') : registerMode ? 'Create patient account' : 'Sign in'} <Icon name="arrow" size={15} />
          </button>
        </form>

        {workspace === 'core' && <button type="button" className="text-button" onClick={() => { setRegisterMode(!registerMode); setError(''); setPassword(''); }}>{registerMode ? 'Back to sign in' : 'Create a patient account'}</button>}
        <div className="login-footer-note"><span>Protected Healthcare Information System · Role-Based Access Control Active</span></div>
      </div>
    </div>
  );
}
