const safeHttps=s=>{try{const u=new URL(s);return u.protocol==='https:'?u.href:null;}catch{return null}};
export const names={maison:'めぞん',nansui:'軟水',pyuto:'ピュート'};
const clean=x=>String(x??'').trim();
const validDate=s=>/^\d{4}-\d{2}-\d{2}$/.test(s);
const dayJST=now=>{const p=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Tokyo',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(now).map(x=>[x.type,x.value]));return p.year+'-'+p.month+'-'+p.day;}
function timestamp(value){if(!value)return NaN;let s=String(value).trim();if(/^\d{4}-\d\d-\d\d[ T]\d\d:\d\d(?:\:\d\d)?$/.test(s))s=s.replace(' ','T')+'+09:00';return Date.parse(s);}
const normalize=s=>clean(s).normalize('NFKC').toLowerCase().replace(/[\s\p{P}\p{S}]/gu,'');
export function containsArtist(event,id){
 const a=[event.performerId,...(Array.isArray(event.performerIds)?event.performerIds:[]),...(Array.isArray(event.trackedPerformers)?event.trackedPerformers:[]),...(Array.isArray(event.performers)?event.performers:[])];
 return a.includes(id);
}
function firstUrl(e){return [e.ticketUrl,...(Array.isArray(e.ticketOptions)?e.ticketOptions.map(o=>o.url||o.sourceUrl):[]),e.sourceUrl,e.discoveryUrl].map(safeHttps).find(Boolean)||null;}
function cancelled(e){return /中止|公演取消|キャンセル|cancelled|canceled/i.test(clean(e.status)+' '+clean(e.ticketStatus));}
function score(e){return (e.source==='theater'?6:0)+(e.source==='fany'?5:0)+(firstUrl(e)?3:0)+(e.ticketUrl?3:0)+(e.officialEventId?2:0);}
const key=e=>[e.date,clean(e.startTime),normalize(e.venue),normalize(e.title)].join('|');
export function selectLive(collections,id,now=new Date()){
 const date=dayJST(now),rows=new Map();
 for(const source of collections){
  for(const e of Array.isArray(source)?source:source?.events||[]){
   const d=clean(e.date);
   if(!containsArtist(e,id)||!validDate(d)||d<date||!clean(e.title)||cancelled(e)||e.category==='stream')continue;
   const time=clean(e.startTime);
   if(d===date&&/^\d\d:\d\d$/.test(time)&&timestamp(d+'T'+time)<now.getTime())continue;
   const candidate={...e,date:d,title:clean(e.title),venue:clean(e.venue)||'会場未確認',startTime:time,link:firstUrl(e)};
   const k=key(candidate),prev=rows.get(k);
   if(!prev||score(candidate)>score(prev))rows.set(k,{...prev,...candidate,link:candidate.link||prev?.link||null});
   else if(!prev.link&&candidate.link)rows.set(k,{...prev,link:candidate.link});
  }
 }
 return [...rows.values()].sort((a,b)=>a.date.localeCompare(b.date)||a.startTime.localeCompare(b.startTime)||a.title.localeCompare(b.title));
}
export function selectStream(data,id,now=new Date()){
 const date=dayJST(now),seen=new Set(),rows=[];
 for(const e of Array.isArray(data)?data:data?.events||[]){
  if(!containsArtist(e,id)||!validDate(clean(e.date))||!clean(e.title)||cancelled(e)||/販売終了|完売|売切/.test(clean(e.status)))continue;
  const end=timestamp(e.saleEndAt),viewEnd=timestamp(e.archiveEnd);
  if(Number.isFinite(end)&&end<now.getTime())continue;
  if(!Number.isFinite(end)&&e.date<date&&(!Number.isFinite(viewEnd)||viewEnd<now.getTime()))continue;
  const link=safeHttps(e.sourceUrl),k=e.id||link||[e.date,e.startTime,e.title].join('|');
  if(seen.has(k)||!link)continue;seen.add(k);
  rows.push({...e,link});
 }
 return rows.sort((a,b)=>a.date.localeCompare(b.date)||clean(a.startTime).localeCompare(clean(b.startTime)));
}
export function fmtDate(date){return String(date||'').replace(/-/g,'/');}
export function fmtDeadline(value){const n=timestamp(value);if(!Number.isFinite(n))return '';return new Intl.DateTimeFormat('ja-JP',{timeZone:'Asia/Tokyo',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false}).format(n);}
export function timecode(s){return [Math.floor(s/60),String(s%60).padStart(2,'0')].join(':');}
export {safeHttps};
