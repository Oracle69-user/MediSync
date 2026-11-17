import React, { useState } from 'react';
import { Icon, Avatar } from './common';

const ROLES = [
  {
    key: 'doctor',
    title: 'Doctor Portal',
    roleLabel: 'Doctor',
    icon: 'pulse',
    defaultUsername: 'saroj.thapa',
    defaultName: 'Saroj Thapa',
    specialty: 'General Practitioner · MD',
    avatarInitials: 'DR',
    avatarTone: 'green',
    description: 'Review assigned patients, inspect chronological medical records, conduct consultations, and prescribe medications.',
    tagClass: 'role-badge-doctor',
  },
  {
    key: 'hospital',
    title: 'Hospital Portal',
    roleLabel: 'Hospital',
    icon: 'building',
    defaultUsername: 'suju',
    defaultName: 'Suju Hospital',
    specialty: 'Hospital Administration',
    avatarInitials: 'SH',
    avatarTone: 'blue',
    description: 'Manage this hospital’s doctors, registered patients, appointments, and authorized records.',
    tagClass: 'role-badge-hospital',
  },
  {
    key: 'receptionist',
    title: 'Reception Portal',
    roleLabel: 'Receptionist',
    icon: 'building',
    defaultUsername: '',
    defaultName: 'Front desk account',
    specialty: 'Front Desk Coordinator',
    avatarInitials: 'FD',
    avatarTone: 'peach',
    description: 'Handle patient registration, monitor waiting room queues, schedule appointments, and dispatch patients to physicians.',
    tagClass: 'role-badge-receptionist',
  },
  {
    key: 'pharmacist',
    title: 'Pharmacy Portal',
    roleLabel: 'Pharmacy Staff',
    icon: 'pill',
    defaultUsername: '',
    defaultName: 'Pharmacy account',
    specialty: 'Chief Dispensary Pharmacist',
    avatarInitials: 'PH',
    avatarTone: 'lavender',
    description: 'Maintain medicine inventory catalog, track stock thresholds & expiries, and fulfill doctor prescriptions safely.',
    tagClass: 'role-badge-pharmacist',
  },
];

export function LoginPage({ onLogin, onRegister, initialRole = 'doctor' }) {
  const [selectedRoleKey, setSelectedRoleKey] = useState(initialRole);
  const activeRoleConfig = ROLES.find((r) => r.key === selectedRoleKey) || ROLES[0];

  const [username, setUsername] = useState(activeRoleConfig.defaultUsername);
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [registerMode, setRegisterMode] = useState(false);
  const [patientName, setPatientName] = useState('');
  const [patientAge, setPatientAge] = useState('');
  const [patientGender, setPatientGender] = useState('Other');

  const handleRoleTabClick = (roleKey) => {
    setSelectedRoleKey(roleKey);
    const target = ROLES.find((r) => r.key === roleKey);
    if (target) {
      setUsername(target.defaultUsername);
      setPassword('');
      setError('');
    }
  };

  const executeLogin = async (overrideUser, overrideRole) => {
    setLoading(true);
    setError('');
    const userToSubmit = overrideUser || username;
    const roleToSubmit = overrideRole || selectedRoleKey;

    try {
      await onLogin({
        username: userToSubmit,
        password,
        role: roleToSubmit,
      });
    } catch (err) {
      setError(err.message || 'Authentication failed. Please verify credentials.');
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

  const handleSubmit = (e) => {
    e.preventDefault();
    executeLogin();
  };

  return (
    <div className="login-page-wrap">
      <div className="login-card">
        {/* Header with MediSync Brand */}
        <div className="login-header">
          <div className="brand">
            <span className="brand-mark"><span /><i /></span>
            <span className="brand-name">medi<span>sync</span><small>HEALTHCARE, IN HARMONY</small></span>
          </div>
          <h2>{registerMode ? 'Create a patient account' : 'Sign in to your Portal'}</h2>
          <p>{registerMode ? 'Create a secure account to review your records and manage doctor access.' : 'Select your portal and sign in with your account credentials.'}</p>
        </div>

        {/* Role Selection Tabs */}
        {!registerMode && <div className="login-role-tabs" role="tablist" aria-label="Portal Roles">
          {ROLES.map((role) => {
            const isActive = selectedRoleKey === role.key;
            return (
              <button
                key={role.key}
                type="button"
                role="tab"
                aria-selected={isActive}
                className={`login-role-btn ${isActive ? 'active' : ''}`}
                onClick={() => handleRoleTabClick(role.key)}
              >
                <Icon name={role.icon} size={18} />
                <strong>{role.roleLabel}</strong>
                <small>{role.key === 'pharmacist' ? 'Dispensary' : role.key === 'receptionist' ? 'Front Desk' : 'Clinical'}</small>
              </button>
            );
          })}
        </div>}

        {/* Role Preview & Description */}
        {!registerMode && <div className="demo-account-box">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <Avatar initials={activeRoleConfig.avatarInitials} tone={activeRoleConfig.avatarTone} />
            <div>
              <strong>{activeRoleConfig.defaultName}</strong>
              <span>{activeRoleConfig.specialty}</span>
            </div>
          </div>
          <span className={`role-badge-pill ${activeRoleConfig.tagClass}`}>
            {activeRoleConfig.roleLabel}
          </span>
        </div>}

        {!registerMode && <p style={{ margin: '0 0 16px', fontSize: 11, color: 'var(--ink-soft)', lineHeight: 1.5 }}>
          {activeRoleConfig.description}
        </p>}

        {error && (
          <div style={{ background: '#fdeded', color: '#c0392b', padding: '9px 12px', borderRadius: 7, fontSize: 11, marginBottom: 14 }}>
            {error}
          </div>
        )}

        {/* Credentials Form */}
        <form className="login-form" onSubmit={registerMode ? executeRegister : handleSubmit}>
          {registerMode && <label>Full name<input value={patientName} onChange={(e) => setPatientName(e.target.value)} required autoComplete="name" /></label>}
          {registerMode && <div className="form-row"><label>Age<input type="number" min="1" max="130" value={patientAge} onChange={(e) => setPatientAge(e.target.value)} required /></label><label>Gender<select value={patientGender} onChange={(e) => setPatientGender(e.target.value)}><option>Other</option><option>Female</option><option>Male</option></select></label></div>}
          <label>
            {registerMode ? 'Username' : 'Username'}
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="Choose a username"
              autoComplete="username"
              required
            />
          </label>

          <label>
            Password
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="At least 10 characters"
              autoComplete={registerMode ? 'new-password' : 'current-password'}
              minLength={registerMode ? 10 : undefined}
              required
            />
          </label>

          <button type="submit" className="login-submit-btn" disabled={loading}>
            {loading ? (registerMode ? 'Creating account...' : 'Authenticating...') : registerMode ? 'Create patient account' : `Enter ${activeRoleConfig.title}`} <Icon name="arrow" size={15} />
          </button>
        </form>

        <button type="button" className="text-button" onClick={() => { setRegisterMode(!registerMode); setError(''); setPassword(''); }}> {registerMode ? 'Back to sign in' : 'Create a patient account'}</button>

        <div className="login-footer-note">
          <span>Protected Healthcare Information System · Role-Based Access Control Active</span>
        </div>
      </div>
    </div>
  );
}
