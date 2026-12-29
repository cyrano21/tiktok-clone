export type ProductTrendObservation={id:string;url:string;title:string;productLabel:string;category:string;observedAt:string;publishedAt?:string;sourcePlatform?:'youtube'|'tiktok';views:number|null;likes:number|null;comments:number|null};
const record=(v:unknown):Record<string,unknown>=>v&&typeof v==='object'&&!Array.isArray(v)?v as Record<string,unknown>:{};
const metric=(v:unknown)=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=0?v:null;
export function parseProductTrendObservations(payload:unknown,now=Date.now()):ProductTrendObservation[]{
 const input=record(payload);if(input.contract!=='orky-public-trend-observations-v1'||!Array.isArray(input.videos))throw new Error('Contrat de recherche indisponible');
 const seen=new Set<string>();
 return input.videos.slice(0,200).flatMap(raw=>{
  const v=record(raw),id=typeof v.id==='string'?v.id:'',url=typeof v.url==='string'?v.url:'',stamp=typeof v.observedAt==='string'?v.observedAt:'';
  const youtube=v.sourcePlatform==='youtube'&&v.observationSource==='youtube_public_atom'&&/^[A-Za-z0-9_-]{11}$/.test(id)&&(url==='https://www.youtube.com/watch?v='+id||url==='https://www.youtube.com/shorts/'+id);
  const tiktok=v.observationSource==='local_agent_public_html'&&/^\d{10,25}$/.test(id)&&new RegExp('^https://www\\.tiktok\\.com/@[A-Za-z0-9._]{1,64}/video/'+id+'$').test(url);
  const identity=youtube?'youtube:'+id:id;
  const published=typeof v.publishedAt==='string'?v.publishedAt:'';
  if((!youtube&&!tiktok)||seen.has(identity)||v.sourceIdentityVerified!==true||typeof v.productLabel!=='string'||!v.productLabel.trim()||typeof v.category!=='string'||!v.category.trim()||typeof v.title!=='string'||!v.title.trim()||!Number.isFinite(Date.parse(stamp))||Date.parse(stamp)>now||now-Date.parse(stamp)>7*86400_000||(youtube&&(!Number.isFinite(Date.parse(published))||Date.parse(published)>Date.parse(stamp))))return [];
  seen.add(identity);
  const a=record(v.metricAvailability);
  return [{id:identity,url,...(youtube?{sourcePlatform:'youtube' as const,publishedAt:published}:{sourcePlatform:'tiktok' as const}),title:v.title.slice(0,500),productLabel:v.productLabel.slice(0,120),category:v.category.slice(0,100),observedAt:stamp,views:a.views===true?metric(v.views):null,likes:!youtube&&a.likes===true?metric(v.likes):null,comments:!youtube&&a.comments===true?metric(v.commentCount):null}];
 }).slice(0,30);
}
export function productResearchUrl(label:string,configured=process.env.NEXT_PUBLIC_ORCHIDY_PRO_URL):string {
 let origin='https://pro.orchidy.fr';
 try {
  const u=new URL(configured||origin);
  if((u.protocol==='https:'||(u.protocol==='http:'&&['localhost','127.0.0.1'].includes(u.hostname)))&&!u.username&&!u.password&&!u.search&&!u.hash&&(u.pathname==='/'||u.pathname===''))origin=u.origin;
 }catch{}
 return origin+'/discover?'+new URLSearchParams({q:label.slice(0,120)}).toString();
}
export async function listProductTrendObservations(fetcher:typeof fetch=fetch,ms=8000):Promise<ProductTrendObservation[]>{
 const controller=new AbortController();
 let timer:ReturnType<typeof setTimeout>;
 const deadline=new Promise<never>((_,reject)=>{timer=setTimeout(()=>{controller.abort();reject(new Error('Délai de recherche dépassé'));},ms);});
 try{return await Promise.race([fetcher('/api/scraper/trend-observations',{cache:'no-store',signal:controller.signal}).then(async r=>{if(!r.ok)throw Error('Source Orky indisponible');return parseProductTrendObservations(await r.json());}),deadline]);}
 finally{clearTimeout(timer!);}
}
