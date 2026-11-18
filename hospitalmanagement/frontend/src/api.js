const BASE = process.env.REACT_APP_API_URL || 'http://127.0.0.1:8001/api';
const ACCESS='careflow_access'; const REFRESH='careflow_refresh';

async function parse(response){
  const data=await response.json().catch(()=>({}));
  if(!response.ok){const err=new Error(data.detail||data.non_field_errors||JSON.stringify(data));err.status=response.status;err.data=data;throw err;}
  return data;
}
export async function request(path,options={}){
  const send=()=>fetch(`${BASE}${path}`,{...options,headers:{...(options.body&&!(options.body instanceof FormData)?{'Content-Type':'application/json'}:{}),...(sessionStorage.getItem(ACCESS)?{Authorization:`Bearer ${sessionStorage.getItem(ACCESS)}`} :{}),...options.headers}});
  let response=await send();
  if(response.status===401&&sessionStorage.getItem(REFRESH)){
    const refreshed=await fetch(`${BASE}/auth/refresh/`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({refresh:sessionStorage.getItem(REFRESH)})});
    if(refreshed.ok){const tokens=await refreshed.json();sessionStorage.setItem(ACCESS,tokens.access);if(tokens.refresh)sessionStorage.setItem(REFRESH,tokens.refresh);response=await send();}
  }
  return parse(response);
}
export const auth={
  login:async credentials=>{const data=await request('/auth/login/',{method:'POST',body:JSON.stringify(credentials)});sessionStorage.setItem(ACCESS,data.access);sessionStorage.setItem(REFRESH,data.refresh);return data.user;},
  register:async data=>{const result=await request('/register-patient/',{method:'POST',body:JSON.stringify(data)});sessionStorage.setItem(ACCESS,result.access);sessionStorage.setItem(REFRESH,result.refresh);return result.user;},
  me:()=>request('/auth/me/'),
  logout:async()=>{try{await request('/auth/logout/',{method:'POST',body:JSON.stringify({refresh:sessionStorage.getItem(REFRESH)})});}finally{sessionStorage.removeItem(ACCESS);sessionStorage.removeItem(REFRESH);}}
};
export const list=data=>Array.isArray(data)?data:(data?.results||[]);
