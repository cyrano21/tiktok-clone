import React, { useEffect, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, StyleSheet } from 'react-native';
import { getAccessToken } from '@/services/authTokenStore';

type Job = {id:string;url:string;createdAt:number;status:string;result?:{sourceUrl:string;title?:string;receivedAt:number;observedAt?:number;htmlSha256?:string;views?:number|null;likes?:number|null;comments?:number|null};product?:{id:string;status:string}};
const statuses:Record<string,string>={queued:'En attente d’un agent',running:'Lecture en cours',observed:'Observation reçue',blocked:'Accès bloqué : intervention humaine',unavailable:'Données indisponibles',expired:'Demande expirée'};
async function call(action:string,body?:object) {
  const token=await getAccessToken();
  if(!token) throw new Error('Connectez-vous de nouveau.');
  const res=await fetch('/api/scraper/local-jobs/'+action,{method:body?'POST':'GET',headers:{authorization:'Bearer '+token,'content-type':'application/json'},...(body?{body:JSON.stringify(body)}:{})});
  if(!res.ok) throw new Error(({400:'Vérifiez les identifiants et la confirmation.',401:'Session expirée.',403:'Administrateur requis.',409:'Source déjà demandée ou produit non vérifié.',429:'Limite de recherches atteinte.',503:'Agent local non activé.'} as Record<number,string>)[res.status]||'Service momentanément indisponible.');
  return (await res.json()).data;
}
export function LocalObservationJobs() {
  const [jobs,setJobs]=useState<Job[]>([]);
  const [url,setUrl]=useState('');
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const [confirm,setConfirm]=useState(false);
  const [selected,setSelected]=useState('');
  const [product,setProduct]=useState('');
  async function load(){try{setJobs(await call('list'));setError('');}catch(e){setError((e as Error).message);}}
  useEffect(()=>{void load();},[]);
  const pending=jobs.some(j=>j.status==='queued'||j.status==='running');
  useEffect(()=>{if(!pending)return;const t=setInterval(()=>void load(),15000);return()=>clearInterval(t);},[pending]);
  async function submit(action:string,body:object){setBusy(true);setError('');try{await call(action,body);setConfirm(false);setSelected('');setProduct('');setUrl('');await load();}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  return <View style={s.card}>
    <Text style={s.title}>Collecte par un agent local</Text>
    <Text style={s.text}>Collez un lien direct vers une vidéo publique TikTok. L’agent lit les informations accessibles et s’arrête si le site demande une vérification. La vidéo reste sur sa plateforme d’origine.</Text>
    <TextInput accessibilityLabel="Lien de la vidéo TikTok" style={s.input} value={url} onChangeText={(v:string)=>{setUrl(v);setConfirm(false);}} placeholder="https://www.tiktok.com/@…/video/…" placeholderTextColor="#94a3b8"/>
    <TouchableOpacity disabled={busy||!url.trim()} style={s.button} onPress={()=>confirm?void submit('enqueue',{url,confirmPublic:true}):setConfirm(true)}><Text style={s.buttonText}>{confirm?'Confirmer la lecture publique':'Demander une observation'}</Text></TouchableOpacity>
    <TouchableOpacity onPress={()=>void load()}><Text style={s.link}>Actualiser l’état</Text></TouchableOpacity>
    {!!error&&<Text accessibilityRole="alert" style={s.error}>{error}</Text>}
    {jobs.map(j=><View key={j.id} style={s.job}>
      <Text style={s.status}>{statuses[j.status]||j.status}</Text><Text selectable style={s.text}>{j.url}</Text>
      {!!j.result?.title&&<Text style={s.title}>{j.result.title}</Text>}
      {!!j.result&&<Text style={s.text}>Source : {j.result.sourceUrl} · reçue le {new Date(j.result.receivedAt*1000).toLocaleString('fr-FR')}</Text>}
      {!!j.result?.htmlSha256&&<Text selectable style={s.text}>Empreinte de la page : {j.result.htmlSha256}</Text>}
      {j.result?.views!=null&&<Text style={s.text}>Vues observées : {j.result.views}</Text>}
      {j.result?.likes!=null&&<Text style={s.text}>J’aime observés : {j.result.likes}</Text>}
      {!!j.product&&<Text style={s.status}>Candidat lié en privé : {j.product.id}</Text>}
      {j.status==='observed'&&<TouchableOpacity onPress={()=>{setSelected(j.id);setProduct('');}}><Text style={s.link}>Associer à un produit publié</Text></TouchableOpacity>}
      {selected===j.id&&<View><Text style={s.text}>Vérifiez que le produit est bien celui de la vidéo. Cette association privée ne constitue pas un droit de diffusion.</Text><TextInput style={s.input} accessibilityLabel="Identifiant canonique du produit" value={product} onChangeText={setProduct}/><TouchableOpacity disabled={busy||!product.trim()} style={s.button} onPress={()=>void submit('associate',{id:j.id,productId:product,confirmIdentity:true})}><Text style={s.buttonText}>Confirmer l’identité du produit</Text></TouchableOpacity></View>}
    </View>)}
  </View>;
}
const s=StyleSheet.create({card:{padding:16,borderRadius:12,backgroundColor:'#172033',gap:10},title:{color:'#f8fafc',fontWeight:'700',fontSize:16},text:{color:'#cbd5e1',fontSize:13},input:{borderWidth:1,borderColor:'#64748b',padding:10,borderRadius:8,color:'#f8fafc'},button:{backgroundColor:'#2563eb',borderRadius:8,padding:12},buttonText:{color:'#fff',fontWeight:'600'},link:{color:'#93c5fd',paddingVertical:6},error:{color:'#fca5a5'},job:{borderTopWidth:1,borderColor:'#475569',paddingTop:10,gap:6},status:{color:'#86efac',fontWeight:'600'}});
