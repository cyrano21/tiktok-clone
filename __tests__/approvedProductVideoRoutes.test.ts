/** @jest-environment node */
// @vitest-environment node
import { NextRequest } from 'next/server';
import { GET as detail } from '../app/api/orchidy/products/[id]/route';
import { GET as listing } from '../app/api/orchidy/products/route';
import { getCommerceProductById,mapOrchidyProduct } from '../src/services/orchidyProducts';
import { VIDEO_AUTHORITY } from '../src/services/approvedProductVideos';

const video={url:'https://res.cloudinary.com/test-cloud/video/upload/v1/test.mp4',validationStatus:'approved',mimeType:'video/mp4'};
const scoped={...video,url:'https://res.cloudinary.com/test-cloud/video/upload/v1/variant.mp4',variantKeys:['v_one']};
const dto={id:'exact',publishedItemId:'exact',catalogProductOriginId:'source',slug:'exact-slug',title:'Fixture product',price:12,currency:'EUR',orderable:true,visible:true,publicationStatus:'published',videoAuthority:VIDEO_AUTHORITY,images:['https://images.test/photo.jpg'],variants:[{id:'v_one'}],videos:[video,scoped]};
describe('product API bridge video authority',()=>{
  const saveFetch=global.fetch;
  const saveEnv=process.env.ORCHIDY_PUBLIC_VIDEO_CLOUD_NAMES;
  beforeEach(()=>{process.env.ORCHIDY_PUBLIC_VIDEO_CLOUD_NAMES='test-cloud';});
  afterEach(()=>{global.fetch=saveFetch;if(saveEnv===undefined)delete process.env.ORCHIDY_PUBLIC_VIDEO_CLOUD_NAMES;else process.env.ORCHIDY_PUBLIC_VIDEO_CLOUD_NAMES=saveEnv;});
  it('only serves correct identity on detail and strips variant video on listing',async()=>{
    global.fetch=async (_url,init)=>{
      expect(init?.cache).toBe('no-store');
      expect(init?.redirect).toBe('error');
      return new Response(JSON.stringify({product:dto,products:[dto]}));
    };
    const exact=await detail(new NextRequest('https://orky.test/api/orchidy/products/exact-slug'),{params:{id:'exact-slug'}});
    expect(exact.status).toBe(200);
    expect((await exact.json()).product.videos).toEqual([video,scoped]);
    const wrong=await detail(new NextRequest('https://orky.test/api/orchidy/products/other'),{params:{id:'other'}});
    expect(wrong.status).toBe(404);
    const list=await listing(new NextRequest('https://orky.test/api/orchidy/products'));
    expect((await list.json()).products[0].videos).toEqual([video]);
  });
  it('legacy marker missing: images survive and no video escapes',async()=>{
    global.fetch=async ()=>new Response(JSON.stringify({product:{...dto,videoAuthority:undefined,videoUrl:video.url,primaryVideo:video}}));
    const result=await detail(new NextRequest('https://orky.test/api/orchidy/products/exact'),{params:{id:'exact'}});
    const {product}=await result.json();
    expect(result.status).toBe(200);
    expect(product.images).toEqual(dto.images);
    expect(product.videos).toEqual([]);
    expect(product.videoUrl).toBeUndefined();
  });
  it('fresh detail read bypasses cached media and does not fall back when revoked',async()=>{
    mapOrchidyProduct(dto);
    let calls=0;
    global.fetch=async()=>{calls++;return new Response(JSON.stringify({product:{...dto,videos:[]}}));};
    expect((await getCommerceProductById('orchidy:exact-slug',{fresh:true}))?.videos).toEqual([]);
    expect(calls).toBe(1);
    global.fetch=async()=>{calls++;return new Response('',{status:404});};
    expect(await getCommerceProductById('orchidy:exact-slug',{fresh:true})).toBeUndefined();
    expect(calls).toBe(2);
  });
});
