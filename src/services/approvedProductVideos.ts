// Public contract only; rights and source-to-product identity are verified by
// the Marketplace authority, never inferred from legacy media fields in Orky.
export const VIDEO_AUTHORITY = 'orchidy-approved-media-v1' as const;
export type ApprovedProductVideo = {
  url: string;
  validationStatus: 'approved';
  mimeType: 'video/mp4' | 'video/webm';
  variantKeys?: string[];
  durationSeconds?: number;
  width?: number;
  height?: number;
};
type RecordValue = Record<string, unknown>;
const isRecord=(v:unknown):v is RecordValue=>!!v&&typeof v==='object'&&!Array.isArray(v);
const key=(v:unknown):v is string=>typeof v==='string'&&v.length>0&&v.length<=200&&v.trim()===v;
const allowedFields=new Set(['url','validationStatus','mimeType','variantKeys','durationSeconds','width','height']);
export function configuredVideoClouds(env:NodeJS.ProcessEnv=process.env):string[] {
  return [...new Set([env.ORCHIDY_PUBLIC_VIDEO_CLOUD_NAMES,env.CLOUDINARY_CLOUD_NAME,env.NEXT_PUBLIC_CLOUDINARY_CLOUD_NAME].flatMap(v=>(v||'').split(',')).map(v=>v.trim()).filter(v=>/^[A-Za-z0-9_-]{1,80}$/.test(v)))];
}
function hosted(value:unknown,mime:string,clouds?:readonly string[]):string|null {
  if(typeof value!=='string'||value.length>2048||value!==value.trim()||/[?#\\%]/.test(value)||value.includes('/../')||value.includes('/./'))return null;
  try {
    const u=new URL(value),p=u.pathname.split('/');
    if(u.protocol!=='https:'||u.hostname!=='res.cloudinary.com'||u.username||u.password||u.port||u.search||u.hash||p[0]!==''||! /^[A-Za-z0-9_-]{1,80}$/.test(p[1]||'')||(clouds&&!clouds.includes(p[1]))||p[2]!=='video'||p[3]!=='upload'||!/^v\d+$/.test(p[4]||''))return null;
    const file=p.slice(5);
    if(!file.length||file.some(x=>!x||x==='.'||x==='..'||! /^[A-Za-z0-9_.-]+$/.test(x))||!(mime==='video/mp4'?/\.mp4$/i:/\.webm$/i).test(file[file.length-1]))return null;
    return u.toString();
  } catch{return null;}
}
export function isVideoLocator(value:unknown):boolean {
  if(typeof value!=='string')return false;
  if(/\.(mp4|webm|mov|m3u8|avi|mkv)(?:$|[?#])/i.test(value.trim()))return true;
  try {const u=new URL(value);return /(^|\.)video\.aliexpress-media\.com$/i.test(u.hostname)||(u.hostname==='res.cloudinary.com'&&/\/video\//i.test(u.pathname))||/(^|\.)(youtube\.com|youtu\.be|vimeo\.com|tiktok\.com|dailymotion\.com|dai\.ly)$/i.test(u.hostname);}catch{return false;}
}
/** For bridge server use pass the explicit cloud allowlist (empty = no
 * media). Client uses the already sanitized bridge product with same rules. */
export function approvedProductVideos(product:unknown,clouds?:readonly string[],includeVariants=true):ApprovedProductVideo[] {
  if(!isRecord(product)||product.videoAuthority!==VIDEO_AUTHORITY||product.publicationStatus!=='published'||product.visible!==true||product.orderable!==true||
    !key(product.publishedItemId)||product.id!==product.publishedItemId||!Array.isArray(product.videos)||product.videos.length>12)return [];
  const variants=Array.isArray(product.variants)?product.variants.filter(isRecord):[];
  const accepted:ApprovedProductVideo[]=[];
  for(const raw of product.videos) {
    if(!isRecord(raw)||Object.keys(raw).some(k=>!allowedFields.has(k))||raw.validationStatus!=='approved'||(raw.mimeType!=='video/mp4'&&raw.mimeType!=='video/webm'))continue;
    const url=hosted(raw.url,raw.mimeType,clouds);
    if(!url)continue;
    // A conflicting duplicate (including a pending version) quarantines the locator.
    if(product.videos.some(other=>isRecord(other)&&other!==raw&&other.url===raw.url&&JSON.stringify(other)!==JSON.stringify(raw)))continue;
    if(raw.variantKeys!==undefined&&(!Array.isArray(raw.variantKeys)||raw.variantKeys.length>100||raw.variantKeys.some(v=>!key(v)||variants.filter(row=>row.id===v).length!==1)||new Set(raw.variantKeys).size!==raw.variantKeys.length))continue;
    const variantKeys=raw.variantKeys as string[]|undefined;
    if(!includeVariants&&variantKeys?.length)continue;
    const dto:ApprovedProductVideo={url,validationStatus:'approved',mimeType:raw.mimeType,...(variantKeys?.length?{variantKeys:[...variantKeys]}:{})};
    for(const field of ['durationSeconds','width','height'] as const) {
      const v=raw[field];if(typeof v==='number'&&Number.isFinite(v)&&v>0)dto[field]=v;
    }
    if(!accepted.some(v=>v.url===dto.url))accepted.push(dto);
  }
  return accepted;
}
export function selectApprovedProductVideos(videos:readonly ApprovedProductVideo[],selectedVariantKey?:string):ApprovedProductVideo[] {
  return videos.filter(v=>!v.variantKeys?.length||!!selectedVariantKey&&v.variantKeys.includes(selectedVariantKey));
}
/** Explicitly strip raw legacy media metadata and any media-as-image URLs. */
export function sanitizeProductVideoBridge(product:RecordValue,includeVariants:boolean,clouds=configuredVideoClouds()):RecordValue {
  const clean={...product};
  const privateFields= ['approvedMediaSet','approvedVideos','sourceVideo','sourceVideoUrl','videoUrl','videoPoster','videoValidationStatus','primaryVideo','videoAuthority'];
  for (const field of privateFields) delete clean[field];
  const videos=approvedProductVideos(product,clouds,includeVariants);
  const marker=product.videoAuthority===VIDEO_AUTHORITY?{videoAuthority:VIDEO_AUTHORITY}:{};
  if(Array.isArray(clean.images))clean.images=clean.images.filter(v=>!isVideoLocator(v));
  for(const field of ['image','thumbnailUrl','coverUrl'])if(isVideoLocator(clean[field]))delete clean[field];
  if(Array.isArray(clean.variants))clean.variants=clean.variants.map(v=>isRecord(v)?Object.fromEntries(Object.entries(v).filter(([field,value])=>!privateFields.includes(field)&&field!=='videos'&&(!['image','imageUrl','thumbnailUrl','thumb'].includes(field)||!isVideoLocator(value)))):v);
  return {...clean,...marker,videos,primaryVideo:videos[0]||null,videoAvailable:videos.length>0,videoValidationStatus:videos.length?'approved':null};
}
