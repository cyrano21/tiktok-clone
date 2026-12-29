import {parseProductTrendObservations,listProductTrendObservations,productResearchUrl} from '../src/services/productTrendObservations';
const id='123456789012345',url='https://www.tiktok.com/@demo/video/'+id;
const now=Date.now();
const base={id,url,sourceIdentityVerified:true,observationSource:'local_agent_public_html',productLabel:'Cooling fitness towel',category:'Sport & Fitness',title:'Observed source',observedAt:new Date(now-1000).toISOString(),views:0,likes:7,metricAvailability:{views:true,likes:false}};
const dto=(videos:unknown[])=>({contract:'orky-public-trend-observations-v1',videos});
describe('product observations independent of viral counters',()=>{
 it('shows exact recent product labels without inventing missing metrics',()=>{
   expect(parseProductTrendObservations(dto([base]),now)[0]).toMatchObject({productLabel:'Cooling fitness towel',views:0,likes:null,comments:null});
   expect(parseProductTrendObservations(dto([{...base,url:'https://evil.test/video/'+id},{...base,sourceIdentityVerified:false},{...base,observedAt:'2026-01-01T00:00:00Z'}]),now)).toEqual([]);
 });
 it('keeps YouTube source separate and dates publication, without inventing engagement',()=>{
   const vid='aB1_cdE2fGh';
   const youtube={...base,id:vid,url:'https://www.youtube.com/shorts/'+vid,sourcePlatform:'youtube',observationSource:'youtube_public_atom',publishedAt:new Date(now-86400_000).toISOString(),metricAvailability:{views:true,likes:true,comments:true},likes:12,commentCount:5};
   const row=parseProductTrendObservations(dto([youtube]),now)[0];
   expect(row).toMatchObject({id:'youtube:'+vid,sourcePlatform:'youtube',publishedAt:youtube.publishedAt,views:0,likes:null,comments:null});
   expect(parseProductTrendObservations(dto([{...youtube,url:'https://evil.test/shorts/'+vid},{...youtube,sourceIdentityVerified:false},{...youtube,publishedAt:new Date(now+10000).toISOString()}]),now)).toEqual([]);
 });
 it('links to native Pro Discover prefilled, never auto-searches or publishes',()=>{
   const u=new URL(productResearchUrl('Cooling towel & case',''));
   expect(u.origin).toBe('https://pro.orchidy.fr');expect(u.pathname).toBe('/discover');
   expect(u.searchParams.get('q')).toBe('Cooling towel & case');expect(Array.from(u.searchParams.keys())).toEqual(['q']);
   expect(new URL(productResearchUrl('Towel','http://localhost:3100')).origin).toBe('http://localhost:3100');
   expect(new URL(productResearchUrl('Towel','https://user@example.com/path')).origin).toBe('https://pro.orchidy.fr');
 });
 it('terminates a hung network and accepts an empty result',async()=>{
   await expect(listProductTrendObservations(()=>new Promise<Response>(()=>{}),20)).rejects.toThrow('Délai');
   expect(await listProductTrendObservations(async()=>({ok:true,json:async()=>dto([])} as Response))).toEqual([]);
 });
});
