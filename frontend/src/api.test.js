import { api } from './api';

const jsonResponse = (payload, status = 200) => ({
  ok: status >= 200 && status < 300,
  status,
  json: async () => payload,
});

beforeEach(() => {
  sessionStorage.clear();
  global.fetch = jest.fn();
});

test('API requests refresh an expired access token once and retry with the new token', async () => {
  sessionStorage.setItem('medisync_access', 'expired-access');
  sessionStorage.setItem('medisync_refresh', 'valid-refresh');
  global.fetch
    .mockResolvedValueOnce(jsonResponse({ detail: 'Unauthorized' }, 401))
    .mockResolvedValueOnce(jsonResponse({ access: 'new-access', refresh: 'new-refresh' }))
    .mockResolvedValueOnce(jsonResponse({ id: 1, role: 'doctor' }));

  await expect(api.getMe()).resolves.toEqual({ id: 1, role: 'doctor' });
  expect(global.fetch).toHaveBeenCalledTimes(3);
  expect(global.fetch.mock.calls[0][1].headers.Authorization).toBe('Bearer expired-access');
  expect(global.fetch.mock.calls[2][1].headers.Authorization).toBe('Bearer new-access');
  expect(sessionStorage.getItem('medisync_access')).toBe('new-access');
  expect(sessionStorage.getItem('medisync_refresh')).toBe('new-refresh');
});

test('Hospital Management sign-in uses the isolated HMS API', async () => {
  global.fetch.mockResolvedValueOnce(jsonResponse({
    access: 'hms-access', refresh: 'hms-refresh', user: { role: 'doctor' },
  }));
  await expect(api.loginHospital({ username: 'doctor', password: 'secret' })).resolves.toMatchObject({
    access: 'hms-access', user: { role: 'doctor' },
  });
  expect(global.fetch).toHaveBeenCalledWith(
    'http://127.0.0.1:8001/api/auth/login/',
    expect.objectContaining({ method: 'POST', body: JSON.stringify({ username: 'doctor', password: 'secret' }) }),
  );
});
