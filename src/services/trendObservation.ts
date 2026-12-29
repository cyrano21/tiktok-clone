/** A trend must be based on a dated source snapshot with actual provider
 * counters; the UI's fetch time and collected comment totals are not proof. */
export function qualifiedTrendObservation(video:{
 externalObservedAt?:string;externalObservationSource?:string;
 metricAvailability?:{views?:boolean;likes?:boolean;comments?:boolean;shares?:boolean};
 viewsCount:number;likesCount:number;commentsCount:number;sharesCount:number;
},now=Date.now()):{observedAt:string;viralStats:{views:number;likes:number;comments:number;shares?:number}}|null{
 const observedAt=video.externalObservedAt||"",time=Date.parse(observedAt);
 if(!Number.isFinite(time)||time>now||now-time>7*24*60*60*1000||!["tiktok_public_html","apify_tiktok_hashtag"].includes(video.externalObservationSource||"")||
    !video.metricAvailability?.views||!video.metricAvailability?.likes||!video.metricAvailability?.comments||
    ![video.viewsCount,video.likesCount,video.commentsCount].every(n=>Number.isSafeInteger(n)&&n>=0))return null;
 return {observedAt,viralStats:{views:video.viewsCount,likes:video.likesCount,comments:video.commentsCount,
   ...(video.metricAvailability?.shares&&Number.isSafeInteger(video.sharesCount)&&video.sharesCount>=0?{shares:video.sharesCount}:{})}};
}
