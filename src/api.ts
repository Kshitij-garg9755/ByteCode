const configuredBase = import.meta.env.VITE_API_BASE_URL || import.meta.env.VITE_API_URL || '/api';
const API_BASE = configuredBase.replace(/\/$/, '');
export const apiUrl=(path:string)=>`${API_BASE}${path}`;
export type SessionUser={id:number;email:string;full_name:string;role:'student'|'faculty'|'admin';roll_number?:string|null;avatar_filename?:string|null;branch?:string|null;semester?:string|null;batch?:string|null;college_id:number};
export type StudentRecord={id?:number;name:string;roll_number:string;email:string;branch:string;semester:string;batch?:string;solved?:number;status:string};
export type CollegeOption={id:number;name:string;slug:string;location:string|null;state:string|null;tagline:string;logo_url:string|null;primary_color:string;secondary_color:string;academic_session:string};
export type CollegeOptions={branches:{id:number;name:string;code:string}[];batches:{id:number;name:string}[];semesters:{id:number;number:number;name:string}[];academic_session:string};
export async function listPublicColleges(search=''){
 return api<CollegeOption[]>(`/public/colleges${search?`?search=${encodeURIComponent(search)}`:''}`);
}
export async function getCollegeOptions(collegeId:number){
 return api<CollegeOptions>(`/public/colleges/${collegeId}/options`);
}
export async function listAllQuestions(publishedOnly=true){
 const pageSize=150;
 const pagePath=`/questions?published_only=${publishedOnly}&limit=${pageSize}&page=`;
 const first=await api<{items:any[];total:number}>(`${pagePath}1`);
 const pageCount=Math.ceil(first.total/pageSize);
 const remaining=await Promise.all(Array.from({length:Math.max(0,pageCount-1)},(_,index)=>api<{items:any[]}>(`${pagePath}${index+2}`)));
 return [ ...first.items, ...remaining.flatMap(page=>page.items) ];
}
export async function api<T>(path:string,options:RequestInit={}){
 const token=localStorage.getItem('cp-token');
 const headers:Record<string,string>={...(options.body instanceof FormData?{}:{'Content-Type':'application/json'}),...(token?{Authorization:`Bearer ${token}`} : {}),...(options.headers as Record<string,string>|undefined)};
 const response=await fetch(apiUrl(path),{...options,headers});
 if(!response.ok){const body=await response.json().catch(()=>({}));const detail=body.detail;throw new Error(typeof detail==='string'?detail:Array.isArray(detail)?detail.map((x:{msg?:string})=>x.msg||'Invalid request').join(', '):`Request failed (${response.status})`)}
 if(response.status===204)return undefined as T;
 return response.json() as Promise<T>;
}
export async function loginApi(email:string,password:string,role:'student'|'admin',collegeId:number){
 const result=await api<{access_token:string;user:SessionUser}>('/auth/login',{method:'POST',body:JSON.stringify({email,password,college_id:collegeId})});
 if(role==='admin'&&result.user.role==='student')throw new Error('Use a faculty or admin account for this preview.');
 if(role==='student'&&result.user.role!=='student')throw new Error('Select Faculty / Admin for this account.');
 localStorage.setItem('cp-token',result.access_token);localStorage.setItem('cp-user',result.user.full_name);localStorage.setItem('cp-role',result.user.role);return result.user;
}
export async function signupApi(name:string,roll_number:string,email:string,password:string,confirmPassword:string,collegeId:number,branch:string,semester:string,batch:string){
 const result=await api<{access_token:string;user:SessionUser}>('/auth/signup',{method:'POST',body:JSON.stringify({name,roll_number,email,password,confirm_password:confirmPassword,college_id:collegeId,branch,semester,batch})});
 localStorage.setItem('cp-token',result.access_token);localStorage.setItem('cp-user',result.user.full_name);localStorage.setItem('cp-role',result.user.role);return result.user;
}
export async function restoreSession(){
 const token=localStorage.getItem('cp-token');if(!token)return null;
 try{const user=await api<SessionUser>('/auth/me');localStorage.setItem('cp-user',user.full_name);localStorage.setItem('cp-role',user.role);return user}
 catch{localStorage.removeItem('cp-token');localStorage.removeItem('cp-user');localStorage.removeItem('cp-role');return null}
}
