import React, { useState } from 'react';
import { Icon, Avatar } from './common';

const ROLES = [
  {
    key: 'doctor',
    title: 'Doctor Portal',
    roleLabel: 'Doctor',
    icon: 'pulse',
    defaultUsername: 'dr.morgan',
    defaultName: 'Dr. Emily Morgan',
    specialty: 'General Practitioner · MD',
    avatarInitials: 'EM',
    avatarTone: 'green',
    description: 'Review assigned patients, inspect chronological medical records, conduct consultations, and prescribe medications.',
    tagClass: 'role-badge-doctor',
  },
  {
    key: 'receptionist',
    title: 'Reception Portal',
    roleLabel: 'Receptionist',
    icon: 'building',
    defaultUsername: 'receptionist.alex',
    defaultName: 'Alex Rivera',
    specialty: 'Front Desk Coordinator',
    avatarInitials: 'AR',
    avatarTone: 'peach',
    description: 'Handle patient registration, monitor waiting room queues, schedule appointments, and dispatch patients to physicians.',
    tagClass: 'role-badge-receptionist',
  },
  {
    key: 'pharmacist',
    title: 'Pharmacy Portal',
    roleLabel: 'Pharmacy Staff',
    icon: 'pill',
    defaultUsername: 'pharma.sam',
    defaultName: 'Sam Chen',
    specialty: 'Chief Dispensary Pharmacist',
    avatarInitials: 'SC',
    avatarTone: 'lavender',
    description: 'Maintain medicine inventory catalog, track stock thresholds & expiries, and fulfill doctor prescriptions safely.',
    tagClass: 'role-badge-pharmacist',
  },
];

export function LoginPage({ onLogin, initialRole = 'doctor' }) {
  const [selectedRoleKey, setSelectedRoleKey] = useState(initialRole);
  const activeRoleConfig = ROLES.find((r) => r.key === selectedRoleKey) || ROLES[0];

  const [username, setUsername] = useState(activeRoleConfig.defaultUsername);
  const [password, setPassword] = useState('password123');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleRoleTabClick = (roleKey) => {
    setSelectedRoleKey(roleKey);
    const target = ROLES.find((r) => r.key === roleKey);
    if (target) {
      setUsername(target.defaultUsername);
      setPassword('password123');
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
        password: password || 'password123',
        role: roleToSubmit,
      });
    } catch (err) {
      setError(err.message || 'Authentication failed. Please verify credentials.');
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
          <h2>Sign in to your Portal</h2>
          <p>Select your operational role to access your dedicated workspace.</p>
        </div>

        {/* Role Selection Tabs */}
        <div className="login-role-tabs" role="tablist" aria-label="Portal Roles">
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
        </div>

        {/* Role Preview & Description */}
        <div className="demo-account-box">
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
        </div>

        <p style={{ margin: '0 0 16px', fontSize: 11, color: 'var(--ink-soft)', lineHeight: 1.5 }}>
          {activeRoleConfig.description}
        </p>

        {error && (
          <div style={{ background: '#fdeded', color: '#c0392b', padding: '9px 12px', borderRadius: 7, fontSize: 11, marginBottom: 14 }}>
            {error}
          </div>
        )}

        {/* Credentials Form */}
        <form className="login-form" onSubmit={handleSubmit}>
          <label>
            Username or Email
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="Username"
              required
            />
          </label>

          <label>
            Password
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              required
            />
          </label>

          <button type="submit" className="login-submit-btn" disabled={loading}>
            {loading ? 'Authenticating...' : `Enter ${activeRoleConfig.title}`} <Icon name="arrow" size={15} />
          </button>
        </form>

        {/* Quick Demo Access Button */}
        <div style={{ marginTop: 12, textAlign: 'center' }}>
          <button
            type="button"
            className="soft-button"
            style={{ width: '100%', height: 36, fontSize: 11 }}
            disabled={loading}
            onClick={() => executeLogin(activeRoleConfig.defaultUsername, activeRoleConfig.key)}
          >
            <Icon name="check" size={14} /> Quick Demo Access as {activeRoleConfig.defaultName}
          </button>
        </div>

        <div className="login-footer-note">
          <span>Protected Healthcare Information System · Role-Based Access Control Active</span>
        </div>
      </div>
    </div>
  );
}
