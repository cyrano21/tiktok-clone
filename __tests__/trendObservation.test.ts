import {qualifiedTrendObservation} from "../src/services/trendObservation";

const time=Date.parse("2026-12-29T18:00:00Z");
const base={externalObservedAt:"2026-12-29T17:00:00Z",externalObservationSource:"tiktok_public_html",
 metricAvailability:{views:true,likes:true,comments:true,shares:false},viewsCount:0,likesCount:0,commentsCount:0,sharesCount:0};
describe("source-observed trend signals",()=>{
 it("preserves actual observed zeros and timestamp, omits unavailable optional metrics",()=>{
  expect(qualifiedTrendObservation(base,time)).toEqual({observedAt:base.externalObservedAt,viralStats:{views:0,likes:0,comments:0}});
  expect(qualifiedTrendObservation({...base,metricAvailability:{...base.metricAvailability,shares:true}},time)?.viralStats.shares).toBe(0);
 });
 it("refuses legacy, stale, future and partial signals instead of forging current evidence",()=>{
  for(const video of [{...base,externalObservedAt:undefined},{...base,externalObservedAt:"2026-12-01T00:00:00Z"},{...base,externalObservedAt:"2026-12-30T00:00:00Z"},{...base,externalObservationSource:"unknown"},{...base,metricAvailability:{...base.metricAvailability,comments:false}},{...base,likesCount:-1}]){
   expect(qualifiedTrendObservation(video,time)).toBeNull();
  }
 });
});
