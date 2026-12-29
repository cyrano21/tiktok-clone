import { approvedProductVideos, sanitizeProductVideoBridge, selectApprovedProductVideos, VIDEO_AUTHORITY } from '../src/services/approvedProductVideos';
const base='https://res.cloudinary.com/verified-cloud/video/upload/v42/';
const good={url:base+'product.mp4',validationStatus:'approved',mimeType:'video/mp4'};
const scoped={...good,url:base+'blue.webm',mimeType:'video/webm',variantKeys:['v_blue']};
const product=(videos:unknown[])=>({id:'publication',publishedItemId:'publication',catalogProductOriginId:'product',slug:'product',publicationStatus:'published',visible:true,orderable:true,videoAuthority:VIDEO_AUTHORITY,variants:[{id:'v_blue'},{id:'v_red'}],videos});
describe('approved product video contract',()=>{
  it('accepts only current strict Marketplace authority and configured Cloudinary',()=>{
    expect(approvedProductVideos(product([good]),['verified-cloud'])).toEqual([good]);
    expect(approvedProductVideos(product([good]),[])).toEqual([]);
    expect(approvedProductVideos({...product([good]),videoAuthority:undefined},['verified-cloud'])).toEqual([]);
    expect(approvedProductVideos({...product([good]),id:'other'},['verified-cloud'])).toEqual([]);
    expect(approvedProductVideos({...product([good]),orderable:false},['verified-cloud'])).toEqual([]);
    for(const url of ['https://tiktok.com/x.mp4','https://youtube.com/x.mp4','https://res.cloudinary.com.evil.example/verified-cloud/video/upload/v42/a.mp4','https://res.cloudinary.com/wrong/video/upload/v42/a.mp4',base+'a.mp4?token=secret',base+'a.webm','https://res.cloudinary.com/verified-cloud/video/upload/a.mp4',base+'../a.mp4']){
      expect(approvedProductVideos(product([{...good,url}]),['verified-cloud'])).toEqual([]);
    }
  });
  it('rejects raw/legacy/ambiguous data and never falls back to primaryVideo/videoUrl',()=>{
    const raw={...product([]),videoUrl:good.url,primaryVideo:good,approvedVideos:[good],approvedMediaSet:{approvedVideos:[good]},images:['https://cdn.test/photo.jpg',good.url,'https://www.tiktok.com/@a/video/1234']};
    const sanitized=sanitizeProductVideoBridge(raw,true,['verified-cloud']);
    expect(sanitized.videos).toEqual([]);
    expect(sanitized.primaryVideo).toBeNull();
    expect(sanitized.images).toEqual(['https://cdn.test/photo.jpg']);
    expect(sanitized).not.toHaveProperty('approvedMediaSet');
    expect(sanitized).not.toHaveProperty('videoUrl');
    expect(approvedProductVideos(product([{...good,sourceUrl:'https://tiktok.com/x'}]),['verified-cloud'])).toEqual([]);
    expect(approvedProductVideos(product([good,{...good,validationStatus:'revoked'}]),['verified-cloud'])).toEqual([]);
  });
  it('requires exact unique variant binding; list strips variant media',()=>{
    const values=approvedProductVideos(product([good,scoped]),['verified-cloud']);
    expect(selectApprovedProductVideos(values,'v_blue')).toHaveLength(2);
    expect(selectApprovedProductVideos(values,'v_red')).toEqual([good]);
    expect(selectApprovedProductVideos(values)).toEqual([good]);
    expect(sanitizeProductVideoBridge(product([good,scoped]),false,['verified-cloud']).videos).toEqual([good]);
    expect(approvedProductVideos(product([{...scoped,variantKeys:['missing']}]),['verified-cloud'])).toEqual([]);
    expect(approvedProductVideos({...product([scoped]),variants:[{id:'v_blue'},{id:'v_blue'}]},['verified-cloud'])).toEqual([]);
  });
});
