import { NextRequest, NextResponse } from 'next/server';
import { timingSafeEqual } from 'node:crypto';
import { backendAuthUrl, sameOriginRequest, readJsonBody, noStore } from '../../../auth/session/_server';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';
const workers = ['claim','complete'];
const admins = ['list','enqueue','associate','share','unshare'];
const respond = (body: unknown, status=200) => noStore(NextResponse.json(body,{status}));

async function forward(request: NextRequest, context: {params:{action:string}}, method:string) {
  const action=context.params.action;
  if (![...workers,...admins].includes(action)) return respond({error:'Not found'},404);
  if ((action==='list') !== (method==='GET')) return respond({error:'Method not allowed'},405);
  const secret=(process.env.SCRAPER_INTERNAL_SECRET||'').trim();
  const workerSecret=(process.env.ORKY_LOCAL_AGENT_TOKEN||'').trim();
  if (process.env.ORKY_LOCAL_AGENT_ENABLED!=='1'||secret.length<32||workerSecret.length<32||workerSecret===secret) return respond({error:'Local agent disabled'},503);
  const auth=request.headers.get('authorization')||'';
  if (!auth.startsWith('Bearer ')) return respond({error:'Authentication required'},401);
  let owner='';
  const worker=workers.includes(action);
  try {
    if (worker) {
      const provided=Buffer.from(auth.slice(7)), expected=Buffer.from(workerSecret);
      if (provided.length!==expected.length||!timingSafeEqual(provided, expected)) return respond({error:'Forbidden'},403);
    } else {
      if (!sameOriginRequest(request)) return respond({error:'Forbidden'},403);
      const me=await fetch(backendAuthUrl('me'),{headers:{authorization:auth},cache:'no-store',signal:AbortSignal.timeout(8000)});
      if (!me.ok) return respond({error:'Session unavailable'},me.status===401?401:502);
      const {user}=await me.json();
      if (user?.role!=='admin'||typeof user.id!=='string'||! /^[A-Za-z0-9_-]{1,128}$/.test(user.id)) return respond({error:'Administrator required'},403);
      owner=user.id;
    }
  } catch { return respond({error:'Authentication unavailable'},502); }
  let body:unknown;
  if(method==='POST') {try { body=await readJsonBody(request); } catch {return respond({error:'Invalid body'},400);}}
  try {
    const base=process.env.SCRAPER_API_INTERNAL_URL||'http://127.0.0.1:8502';
    const upstream=await fetch(base.replace(/\/$/,'')+'/api/local-jobs/'+action,{
      method,headers:{'x-scraper-internal-secret':secret,'x-orky-job-role':worker?'worker':'admin','x-orky-job-owner':owner,'content-type':'application/json'},
      ...(method==='POST'?{body:JSON.stringify(body)}:{}),cache:'no-store',signal:AbortSignal.timeout(10000)
    });
    return respond(await upstream.json(),upstream.status);
  } catch {return respond({error:'Queue unavailable'},502);}
}
export const GET=(r:NextRequest,c:{params:{action:string}})=>forward(r,c,'GET');
export const POST=(r:NextRequest,c:{params:{action:string}})=>forward(r,c,'POST');
