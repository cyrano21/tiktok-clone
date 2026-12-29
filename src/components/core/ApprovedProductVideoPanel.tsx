import React, { useEffect, useRef, useState } from 'react';
import { selectApprovedProductVideos, type ApprovedProductVideo } from '@/services/approvedProductVideos';

type Props = {
  videos:readonly ApprovedProductVideo[];
  selectedVariantKey?:string;
  /** A fresh detail read is required before attaching any media URL. */
  verify:()=>Promise<readonly ApprovedProductVideo[]>;
};

export function ApprovedProductVideoPanel({videos,selectedVariantKey,verify}:Props) {
  const available=selectApprovedProductVideos(videos,selectedVariantKey);
  const [selected,setSelected]=useState<ApprovedProductVideo|null>(null);
  const [busy,setBusy]=useState(false);
  const [failed,setFailed]=useState('');
  const attempt=useRef(0);
  const player=useRef<HTMLVideoElement>(null);
  // A stale request cannot attach a URL after variant changes or unmount.
  useEffect(()=>{setSelected(null);setBusy(false);setFailed('');return()=>{attempt.current++;};},[selectedVariantKey]);
  const active=selected ? available.find(v=>v.url===selected.url&&v.mimeType===selected.mimeType) : undefined;
  async function choose(video:ApprovedProductVideo) {
    const current=++attempt.current;
    setBusy(true);setSelected(null);setFailed('');
    try {
      const currentVideos=selectApprovedProductVideos(await verify(),selectedVariantKey);
      if(current!==attempt.current)return;
      const match=currentVideos.find(v=>v.url===video.url&&v.mimeType===video.mimeType);
      if(!match){setFailed('Cette vidéo n’est plus disponible. Les photos et la description restent accessibles.');return;}
      setSelected(match);
    } catch {if(current===attempt.current)setFailed('La disponibilité de la vidéo ne peut pas être vérifiée.');}
    finally {if(current===attempt.current)setBusy(false);}
  }
  function close() {attempt.current++;setSelected(null);setBusy(false);setFailed('');}
  useEffect(()=>{
    function pauseHidden(){if(document.visibilityState==='hidden')player.current?.pause();}
    document.addEventListener('visibilitychange',pauseHidden);
    return()=>document.removeEventListener('visibilitychange',pauseHidden);
  },[]);
  return <section aria-label="Vidéos approuvées du produit" style={{margin:16,padding:16,borderRadius:12,background:'#171329',border:'1px solid #3B2D65',color:'#f8fafc'}}>
    <h2 style={{fontSize:17,margin:'0 0 10px'}}>Vidéos du produit</h2>
    {!available.length?<p style={{fontSize:14,color:'#cbd5e1',margin:0}}>Aucune vidéo approuvée disponible pour ce produit et cette variante. Consultez les photos ci-dessus.</p>:<>
      <div style={{display:'flex',gap:8,flexWrap:'wrap'}}>
        {available.map((video,i)=><button type="button" key={video.url} disabled={busy} onClick={()=>void choose(video)} aria-pressed={active?.url===video.url} style={{padding:'10px 12px',minHeight:44,color:'#fff',background:'#4338ca',border:0,borderRadius:8,cursor:'pointer'}}>Voir la vidéo{available.length>1?' '+(i+1):''}</button>)}
        {(active||busy)&&<button type="button" onClick={close} style={{padding:'10px 12px',minHeight:44,color:'#fff',background:'#374151',border:0,borderRadius:8}}>Fermer la vidéo</button>}
      </div>
      {busy&&<p role="status">Vérification de la vidéo…</p>}
      {failed&&<p role="alert" style={{color:'#fca5a5'}}>{failed}</p>}
      {active&&selected&&!failed&&<video ref={player} key={selected.url} controls playsInline preload="none" aria-label="Vidéo approuvée du produit" onError={()=>setFailed('Lecture indisponible. Réessayez ou consultez les photos.')} style={{display:'block',width:'100%',maxHeight:420,marginTop:12,borderRadius:8,background:'#000'}}>
        <source src={selected.url} type={selected.mimeType} onError={()=>setFailed('Lecture indisponible. Réessayez ou consultez les photos.')}/>
        Votre navigateur ne peut pas lire cette vidéo. Consultez les photos.
      </video>}
    </>}
  </section>;
}
