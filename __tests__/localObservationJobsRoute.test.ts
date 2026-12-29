/** @jest-environment node */
import { NextRequest } from 'next/server';
import { GET, POST } from '../app/api/scraper/local-jobs/[action]/route';

describe('isolated local observation route',()=>{
  const saved={...process.env};
  const realFetch=global.fetch;
  const worker='w'.repeat(40);
  beforeEach(()=>{
    process.env.ORKY_LOCAL_AGENT_ENABLED='1';
    process.env.ORKY_LOCAL_AGENT_TOKEN=worker;
    process.env.SCRAPER_INTERNAL_SECRET='s'.repeat(40);
    process.env.API_BACKEND_URL='http://backend:4000';
    process.env.SCRAPER_API_INTERNAL_URL='http://scraper:8502';
  });
  afterEach(()=>{process.env={...saved};global.fetch=realFetch;});
  const request=(action:string, token:string, post=false, origin?:string)=>new NextRequest('https://orky.test/api/scraper/local-jobs/'+action,{method:post?'POST':'GET',headers:{authorization:'Bearer '+token,...(origin?{origin}:{})},...(post?{body:JSON.stringify({url:'https://www.tiktok.com/@demo/video/123456789012345',owner:'injected'})}:{})});
  const ctx=(action:string)=>({params:{action}});
  test('worker cannot act as admin; user cannot claim; disabled fails closed',async()=>{
    global.fetch=jest.fn(async()=>new Response(JSON.stringify({user:{id:'u',role:'member'}})));
    expect((await GET(request('list',worker),ctx('list'))).status).toBe(403);
    expect((await POST(request('claim','user',true),ctx('claim'))).status).toBe(403);
    process.env.ORKY_LOCAL_AGENT_ENABLED='0';
    expect((await POST(request('claim',worker,true),ctx('claim'))).status).toBe(503);
  });
  test('admin identity comes exclusively from backend; worker token not forwarded',async()=>{
    const mock=jest.fn(async (url: string|URL|Request,init?:RequestInit)=>{
      if(String(url).includes('/v1/auth/me'))return new Response(JSON.stringify({user:{id:'real-owner',role:'admin'}}));
      const headers=new Headers(init?.headers);
      expect(headers.get('x-orky-job-owner')).toBe('real-owner');
      expect(headers.get('x-orky-job-role')).toBe('admin');
      expect(headers.get('authorization')).toBeNull();
      return new Response(JSON.stringify({data:{id:'job'}}));
    });
    global.fetch=mock as typeof fetch;
    expect((await POST(request('enqueue','admin',true),ctx('enqueue'))).status).toBe(200);
    expect(mock).toHaveBeenCalledTimes(2);
    expect((await POST(request('enqueue','admin',true,'https://evil.test'),ctx('enqueue'))).status).toBe(403);
  });
  test('authenticated worker receives only fixed internal action',async()=>{
    global.fetch=jest.fn(async (url, init)=>{
      expect(String(url)).toBe('http://scraper:8502/api/local-jobs/claim');
      const headers=new Headers(init?.headers);
      expect(headers.get('x-orky-job-role')).toBe('worker');
      expect(headers.get('x-orky-job-owner')).toBe('');
      expect(headers.get('authorization')).toBeNull();
      return new Response(JSON.stringify({data:null}));
    }) as typeof fetch;
    expect((await POST(request('claim',worker,true),ctx('claim'))).status).toBe(200);
    expect((await POST(request('refresh',worker,true),ctx('refresh'))).status).toBe(404);
  });
});
