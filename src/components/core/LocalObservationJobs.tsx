import React, { useEffect, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, StyleSheet, Linking } from 'react-native';
import { productResearchUrl } from '@/services/productTrendObservations';
import { getAccessToken } from '@/services/authTokenStore';

type Observation={url:string;title?:string;observedAt?:number;publishedAt?:number;sourcePlatform?:string;htmlSha256?:string;views?:number|null;likes?:number|null;comments?:number|null};
type Job = {id:string;url:string;createdAt:number;status:string;result?:(Omit<Observation,'url'>&{sourceUrl:string;receivedAt:number;observations?:Observation[]});product?:{id:string;status:string};sharedObservations?:{url:string;category:string;productLabel?:string}[]};
const categories=["Mode & Accessoires","Bijoux & Montres","Beauté & Soins","Maison & Décoration","Cuisine & Art de la table","Sport & Fitness","High-Tech & Gadgets","Bébé & Enfants","Animaux","Auto & Moto","Jardin & Extérieur","Bureau & Productivité","Jeux & Loisirs créatifs"];
const statuses:Record<string,string>={queued:'En attente d’un agent',running:'Lecture en cours',observed:'Observation reçue',blocked:'Accès bloqué : intervention humaine',unavailable:'Données indisponibles',expired:'Demande expirée'};
async function call(action:string,body?:object) {
  const token=await getAccessToken();
  if(!token) throw new Error('Connectez-vous de nouveau.');
  const res=await fetch('/api/scraper/local-jobs/'+action,{signal:AbortSignal.timeout(20000),method:body?'POST':'GET',headers:{authorization:'Bearer '+token,'content-type':'application/json'},...(body?{body:JSON.stringify(body)}:{})});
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
  const [share,setShare]=useState<{id:string;url:string}|null>(null);
  const [category,setCategory]=useState('');
  const [productLabel,setProductLabel]=useState('');
  async function load(){try{setJobs(await call('list'));setError('');}catch(e){setError((e as Error).message);}}
  useEffect(()=>{void load();},[]);
  const pending=jobs.some(j=>j.status==='queued'||j.status==='running');
  useEffect(()=>{if(!pending)return;const t=setInterval(()=>void load(),15000);return()=>clearInterval(t);},[pending]);
  async function submit(action:string,body:object){setBusy(true);setError('');try{await call(action,body);setConfirm(false);setSelected('');setProduct('');setUrl('');setShare(null);setCategory('');setProductLabel('');await load();}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  return <View style={s.card}>
    <Text style={s.title}>Collecte par un agent local</Text>
    <Text style={s.text}>Collez le lien public d’un profil marchand ou d’une vidéo TikTok, ou l’adresse exacte d’une chaîne YouTube (youtube.com/channel/UC…). L’agent recherche jusqu’à cinq observations de ce profil et s’arrête si le site demande une vérification. Vous choisissez ensuite les observations pertinentes et leur catégorie pour la recherche de produits dans Orchidy Pro. Les vidéos restent sur leur plateforme d’origine.</Text>
    <TextInput accessibilityLabel="Lien public TikTok ou chaîne YouTube" style={s.input} value={url} onChangeText={(v:string)=>{setUrl(v);setConfirm(false);}} placeholder="https://www.youtube.com/channel/UC…" placeholderTextColor="#94a3b8"/>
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
      {j.status==='observed'&&!!j.result?.title&&<TouchableOpacity onPress={()=>{setSelected(j.id);setProduct('');}}><Text style={s.link}>Associer à un produit publié</Text></TouchableOpacity>}
      {j.status==='observed'&&(j.result?.observations||((j.result?.title)?[{...j.result,url:j.url}]:[])).map(obs=>{
        const shared=j.sharedObservations?.find(r=>r.url===obs.url);
        return <View style={s.job} key={obs.url}>
          <Text style={s.title}>{obs.title}</Text><Text selectable style={s.text}>{obs.url}</Text>
          {obs.views!=null&&<Text style={s.text}>Vues observées : {obs.views}</Text>}
          {obs.publishedAt!=null&&<Text style={s.text}>Publié le {new Date(obs.publishedAt*1000).toLocaleString('fr-FR')}</Text>}
          {obs.observedAt&&<Text style={s.text}>Observé le {new Date(obs.observedAt*1000).toLocaleString('fr-FR')}</Text>}
          {shared?<><Text style={s.status}>Observation partagée : {shared.productLabel||'Produit à préciser'} · {shared.category}</Text>{!!shared.productLabel&&<TouchableOpacity onPress={()=>{void Linking.openURL(productResearchUrl(shared.productLabel||''));}}><Text style={s.link}>Rechercher ce produit chez les fournisseurs (Orchidy Pro) ↗</Text></TouchableOpacity>}<TouchableOpacity onPress={()=>void submit('unshare',{id:j.id,videoUrl:obs.url})}><Text style={s.link}>Retirer du partage</Text></TouchableOpacity></>:<TouchableOpacity onPress={()=>{setShare({id:j.id,url:obs.url});setCategory('');setProductLabel('');}}><Text style={s.link}>Examiner pour la recherche produit</Text></TouchableOpacity>}
          {share?.id===j.id&&share.url===obs.url&&<View style={s.job}>
            <Text style={s.text}>Choisissez la catégorie du produit réellement présenté. Le lien public, un extrait du titre et les compteurs observés seront partagés avec la recherche Orky/Pro. Ceci ne confirme ni identité fournisseur ni ventes ni droit de diffusion.</Text>
            <TextInput accessibilityLabel="Nom du produit observé" placeholder="Ex. lampe de bureau LED" placeholderTextColor="#94a3b8" value={productLabel} onChangeText={setProductLabel} style={s.input} maxLength={120}/>
            {categories.map(c=><TouchableOpacity key={c} onPress={()=>setCategory(c)} accessibilityRole="button" accessibilityState={{selected:category===c}} style={s.option}><Text style={s.link}>{category===c?'✓ ':''}{c}</Text></TouchableOpacity>)}
            <TouchableOpacity disabled={busy||!category||productLabel.trim().length<3} style={s.button} onPress={()=>void submit('share',{id:j.id,videoUrl:obs.url,category,productLabel,confirmShare:true})}><Text style={s.buttonText}>Confirmer le partage des observations</Text></TouchableOpacity>
          </View>}
        </View>})}
      {selected===j.id&&<View><Text style={s.text}>Vérifiez que le produit est bien celui de la vidéo. Cette association privée ne constitue pas un droit de diffusion.</Text><TextInput style={s.input} accessibilityLabel="Identifiant canonique du produit" value={product} onChangeText={setProduct}/><TouchableOpacity disabled={busy||!product.trim()} style={s.button} onPress={()=>void submit('associate',{id:j.id,productId:product,confirmIdentity:true})}><Text style={s.buttonText}>Confirmer l’identité du produit</Text></TouchableOpacity></View>}
    </View>)}
  </View>;
}
const s=StyleSheet.create({card:{padding:16,borderRadius:12,backgroundColor:'#172033',gap:10},title:{color:'#f8fafc',fontWeight:'700',fontSize:16},text:{color:'#cbd5e1',fontSize:13},input:{borderWidth:1,borderColor:'#64748b',padding:10,borderRadius:8,color:'#f8fafc'},button:{backgroundColor:'#2563eb',borderRadius:8,padding:12},buttonText:{color:'#fff',fontWeight:'600'},link:{color:'#93c5fd',paddingVertical:6},error:{color:'#fca5a5'},job:{borderTopWidth:1,borderColor:'#475569',paddingTop:10,gap:6},status:{color:'#86efac',fontWeight:'600'},option:{paddingVertical:3}});
