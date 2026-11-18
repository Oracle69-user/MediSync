import React from 'react';
import '@testing-library/jest-dom';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import App from './App';

const jsonResponse=(data,status=200)=>({ok:status<400,status,json:async()=>data});

beforeEach(()=>{sessionStorage.clear();window.history.replaceState({},'','/');global.fetch=jest.fn(async(url,options={})=>{
  const path=String(url).replace(/^.*\/api/,'');
  if(path==='/auth/login/')return jsonResponse({access:'access-token',refresh:'refresh-token',user:{id:1,username:'doctor',name:'Dr Dev Shah',role:'doctor'}});
  if(path==='/dashboard/')return jsonResponse({role:'doctor',patients:1,appointments_today:1,waiting:0,completed_consultations:0});
  if(path==='/appointments/')return jsonResponse({results:[]});
  if(path==='/patients/')return jsonResponse({results:[{id:1,patient_id:'PT-1001',full_name:'Fictional Patient',gender:'other'}]});
  if(path==='/doctors/')return jsonResponse([{id:1,display_name:'Dr Dev Shah'}]);
  return jsonResponse({results:[]});
});});

test('staff login opens a role-scoped workspace and loads connected patient data',async()=>{
  render(<App/>);
  fireEvent.change(screen.getByLabelText('Username'),{target:{value:'doctor'}});
  fireEvent.change(screen.getByLabelText('Password'),{target:{value:'HospitalDemo!2026'}});
  fireEvent.click(screen.getByRole('button',{name:/sign in securely/i}));
  expect(await screen.findByRole('heading',{name:'Doctor workspace overview'})).toBeInTheDocument();
  expect(global.fetch).toHaveBeenCalledWith(
    'http://127.0.0.1:8001/api/auth/login/',
    expect.objectContaining({method:'POST'}),
  );
  const navigation=within(screen.getByRole('navigation'));
  expect(navigation.getByRole('button',{name:/Appointments/})).toBeInTheDocument();
  expect(screen.queryByRole('button',{name:'Staff'})).not.toBeInTheDocument();
  fireEvent.click(navigation.getByRole('button',{name:/Patients/}));
  expect(await screen.findByText('Fictional Patient')).toBeInTheDocument();
  await waitFor(()=>expect(global.fetch).toHaveBeenCalledWith(expect.stringContaining('/patients/'),expect.any(Object)));
});

test('shared MediSync login hands an authenticated HMS session into this app',async()=>{
  window.history.replaceState({},'', '/#access=handoff-access&refresh=handoff-refresh');
  global.fetch.mockImplementation(async(url)=>{
    const path=String(url).replace(/^.*\/api/,'');
    if(path==='/auth/me/')return jsonResponse({id:1,username:'doctor',name:'Dr Dev Shah',role:'doctor'});
    if(path==='/dashboard/')return jsonResponse({role:'doctor',patients:1,appointments_today:1,waiting:0,completed_consultations:0});
    return jsonResponse({results:[]});
  });
  render(<App/>);
  expect(await screen.findByRole('heading',{name:'Doctor workspace overview'})).toBeInTheDocument();
  expect(sessionStorage.getItem('careflow_access')).toBe('handoff-access');
  expect(sessionStorage.getItem('careflow_refresh')).toBe('handoff-refresh');
  expect(window.location.hash).toBe('');
});
