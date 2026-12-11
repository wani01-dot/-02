'use strict';
const $=id=>document.getElementById(id);
const groups={maison:'めぞんの「ねこ日記」',pyuto:'ピュートの健康放送',nansui:'軟水のグビビラジオ'};
const norm=s=>s.normalize('NFKC').toLowerCase().replace(/[ァ-ヶ]/gu,c=>String.fromCharCode(c.charCodeAt(0)-96)).replace(/[^\p{L}\p{N}ー]/gu,'');
const clock=t=>[Math.floor(t/60),String(t%60).padStart(2,'0')].join(':');
const nodes=(name,cls,text)=>{const x=document.createElement(name);if(cls)x.className=cls;if(text!=null)x.textContent=text;return x};
const btn=(text,cls,fn)=>{const b=nodes('button',cls,text);b.type='button';b.addEventListener('click',fn);return b};
const link=(text,cls,url)=>{const a=nodes('a',cls,text);a.href=url;a.target='_blank';a.rel='noopener noreferrer';return a};
let episodes=[],group='all',limit=14,saved=new Set(),seek=null;
try{saved=new Set(JSON.parse(localStorage.getItem('three-radio-favorites-v1')||'[]'));}catch{}
const audio=$('audio');
audio.addEventListener('loadedmetadata',()=>{if(seek!=null&&seek<audio.duration)audio.currentTime=seek;});
audio.addEventListener('error',()=>{if(!$('player').hidden)$('player-note').textContent='再生できないときは、カードの「stand.fm」で開いてください。';});
function play(e,t){
 if(!e.audio)return;
 $('player').hidden=false;$('now').textContent=e.title;
 $('player-note').textContent=t==null?'':clock(t)+' ごろから';
 seek=t??0;
 if(audio.src!==e.audio){audio.src=e.audio;}else if(audio.readyState){audio.currentTime=seek;}
 audio.play().catch(()=>{});
}
$('close-audio').onclick=()=>{audio.pause();$('player').hidden=true;};
function matched(e,q){
 if(!q)return [];
 const hits=[];
 for(const [s,t] of e.spoken)if(norm(s).includes(q))hits.push({s,t,kind:'台詞・音声確認済み'});
 if(!$('spoken-only').checked){
  if(norm(e.title).includes(q))hits.push({s:e.title,t:null,kind:'タイトル'});
  for(const [s,t] of e.topics)if(norm(s).includes(q)&&!hits.some(h=>h.t===t&&norm(h.s)===norm(s)))hits.push({s,t,kind:'話題'});
 }
 return hits;
}
function card(e,hits){
 const c=nodes('article','card'),top=nodes('div','cardhead'),cover=nodes(e.img?'img':'span','cover',e.img?null:'◉'),body=nodes('div'),heading=nodes('h3',null,e.title);
 if(e.img){cover.src=e.img;cover.alt='';cover.loading='lazy';cover.addEventListener('error',()=>cover.replaceWith(nodes('span','cover','◉')));}
 body.append(nodes('div','meta',groups[e.grp]+' · '+e.date.replaceAll('-','/')),heading);
 const star=btn(saved.has(e.id)?'★':'☆','save',()=>{
  if(saved.has(e.id))saved.delete(e.id);else saved.add(e.id);
  try{localStorage.setItem('three-radio-favorites-v1',JSON.stringify([...saved]));}catch{}
  star.textContent=saved.has(e.id)?'★':'☆';star.setAttribute('aria-pressed',String(saved.has(e.id)));
  if($('favorites').checked)render();
 });
 star.setAttribute('aria-label','お気に入り');star.setAttribute('aria-pressed',String(saved.has(e.id)));
 top.append(cover,body,star);c.append(top);
 const lines=hits.length?hits.filter(h=>h.kind!=='タイトル').slice(0,3):$('spoken-only').checked?e.spoken.slice(0,3).map(([s,t])=>({s,t,kind:'台詞・音声確認済み'})):e.topics.slice(0,1).map(([s,t])=>({s,t,kind:'話題'}));
 for(const {s,t,kind} of lines){
  const box=nodes('div','scene');
  box.append(nodes('span','stamp',kind+(t!=null?' · '+clock(t):'')),nodes('p',null,s));
  if(e.audio&&t!=null)box.append(btn('このあたりから聴く',null,()=>play(e,t)));
  c.append(box);
 }
 const row=nodes('div','links');
 if(e.audio)row.append(btn('ここで聴く','listen',()=>play(e,null)));
 row.append(link('stand.fm',null,'https://stand.fm/episodes/'+e.id));
 if(e.yt)row.append(link('YouTube版','yt','https://www.youtube.com/watch?v='+e.yt));
 c.append(row);return c;
}
function render(){
 const q=norm($('query').value),found=[],onlySpoken=$('spoken-only').checked;
 for(const e of episodes){
  if((group!=='all'&&group!==e.grp)||($('video-only').checked&&!e.yt)||($('favorites').checked&&!saved.has(e.id))||(onlySpoken&&!e.spoken.length))continue;
  const h=matched(e,q);if(!q||h.length)found.push([e,h]);
 }
 if(q)found.sort((a,b)=>Number(b[1][0]?.kind.includes('台詞'))-Number(a[1][0]?.kind.includes('台詞')));
 $('list-label').textContent=q?'検索結果':$('favorites').checked?'お気に入り':onlySpoken?'台詞のある放送':'新しい放送';
 $('count').textContent=found.length+'件';
 $('results').replaceChildren(...found.slice(0,limit).map(([e,h])=>card(e,h)));
 if(!found.length)$('results').append(nodes('p','empty',q?'見つかりませんでした。短い言葉や別の表記でも試せます。':'この条件に合う放送はありません。'));
 $('more').hidden=found.length<=limit;
}
function reset(){limit=14;render();}
$('search').onsubmit=e=>{e.preventDefault();reset();$('query').blur();};
$('query').addEventListener('search',reset);
document.querySelectorAll('[data-query]').forEach(e=>e.onclick=()=>{$('query').value=e.dataset.query;reset();});
document.querySelectorAll('[data-group]').forEach(e=>e.onclick=()=>{group=e.dataset.group;document.querySelectorAll('[data-group]').forEach(x=>x.setAttribute('aria-pressed',String(x===e)));reset();});
$('video-only').onchange=$('favorites').onchange=$('spoken-only').onchange=reset;
$('more').onclick=()=>{limit+=14;render();};
const futureGroups={'6667f701b3df4313860f5375':'maison','6a3900eaf16ae5c2da4b4c6e':'pyuto','66322c10875ed51dcff6f192':'nansui'};
function importCalendar(snapshot,calendar){
 const seen=new Set(snapshot.map(e=>e.id));
 const cover=Object.fromEntries(Object.keys(groups).map(g=>[g,snapshot.find(e=>e.grp===g&&e.img)?.img||'']));
 for(const item of calendar){
  const {episodeId:id, title, channelId, publishedAt, airAt}=item;
  const grp=futureGroups[channelId],date=String(publishedAt||airAt||'').slice(0,10);
  if(!grp||seen.has(id)||!/^[a-f0-9]{24}$/.test(id||'')||!/^\d{4}-\d{2}-\d{2}$/.test(date)||typeof title!=='string'||item.forecast)continue;
  if(Date.parse(publishedAt||airAt)>Date.now()&&item.kind!=='アーカイブ公開')continue;
  const topics=[];
  for(const line of String(item.description||'').split('\n')){
   const m=line.match(/^\s*(\d{1,2}:\d{2}(?::\d{2})?)[　 \-–]+(.{1,38})$/u);
   if(m&&topics.length<15)topics.push([m[2],m[1].split(':').reduce((a,b)=>a*60+Number(b),0)]);
  }
  snapshot.push({id,title,grp,date,img:cover[grp],audio:'',yt:'',spoken:[],topics});seen.add(id);
 }
 return snapshot.sort((a,b)=>b.date.localeCompare(a.date)||b.id.localeCompare(a.id));
}
const read=url=>fetch(url).then(r=>{if(!r.ok)throw Error();return r.json();});
read('radio.json?v=2').then(data=>{
 episodes=data;render();
 read('../radio_events.json').then(extra=>{if(Array.isArray(extra)){episodes=importCalendar(data,extra);render();}}).catch(()=>{});
}).catch(()=>{$('results').textContent='放送一覧を読み込めませんでした。ページを開き直してください。';});
