import {artists} from './data.mjs';
import {selectLive,selectStream,fmtDate,fmtDeadline,timecode,safeHttps} from './events.mjs';
const app=document.getElementById('app');
const root=new URL('../',import.meta.url),base=new URL('./',import.meta.url);
const preview=location.hostname.endsWith('.chatgpt.site');
const href=(p='')=>new URL(p,root).href;
const route=(slug='')=>new URL(slug?slug+'/':'./',base).href;
const icons={calendar:'<svg aria-hidden="true" viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v5m10-5v5M3 11h18m-14 4h3m4 0h3"/></svg>',play:'<svg aria-hidden="true" viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="m10 9 6 3-6 3z"/></svg>',more:'<svg aria-hidden="true" viewBox="0 0 24 24"><path d="M4 6h16M4 12h16M4 18h16"/></svg>'};
const el=(tag,cls,txt)=>{const x=document.createElement(tag);if(cls)x.className=cls;if(txt!==undefined&&txt!==null)x.textContent=txt;return x};
function link(text,url,cls='textlink',external=true){const a=el('a',cls,text);a.href=external?safeHttps(url)||'#':url;if(external){a.target='_blank';a.rel='noopener noreferrer';}return a;}
const shell=el('div','shell');
if(preview)shell.append(el('p','preview-badge','本人限定プレビュー｜本番未変更・公演データは取得時点のスナップショット'));
app.replaceChildren(shell);
const id=document.body.dataset.artist,artist=artists[id];
document.body.dataset.theme=artist?.theme||'directory';
if(artist)document.querySelector('meta[name=theme-color]')?.setAttribute('content',artist.theme==='black'?'#151416':artist.theme==='editorial'?'#f5f4ef':'#101d2a');
function header(a){
 const h=el('header','top'),bar=el('div','bar');
 bar.append(link(a?'‹ 特集一覧':'‹ その他',a?route():href(),'back',false),el('span','brand','ワラいどっとこむ'),link('本サイト',href(),'back-end',false));h.append(bar);
 if(a){const nav=el('nav','artists-nav');nav.setAttribute('aria-label','コンビ切り替え');for(const item of Object.values(artists)){const x=link(item.name,route(item.slug),'',false);if(item.id===a.id)x.setAttribute('aria-current','page');nav.append(x);}h.append(nav);}
 shell.append(h);
}
function bottom(a){
 const n=el('nav','bottom');n.setAttribute('aria-label','メインメニュー');
 const links=[['calendar','カレンダー',href(a?'?performer='+a.id:'')],['play','配信','#schedule'],['more','芸人特集',route()]];
 if(!a)links[1][2]=href();
 for(const [i,name,url] of links){const x=link(name,url,i==='more'?'active':'',false);const span=el('span');span.innerHTML=icons[i];x.prepend(span);if(i==='more')x.setAttribute('aria-current','page');if(i==='play'&&a)x.addEventListener('click',()=>{showSchedule('stream');});n.append(x);}
 document.body.append(n);
}
function section(no,label,title,id,intro){const s=el('section','part');s.id=id;s.append(el('p','section-mark',no+' / '+label),el('h2','heading',title));if(intro)s.append(el('p','intro',intro));shell.append(s);return s;}
function directory(){
 header();const body=el('section','directory');body.append(el('p','section-mark','WARAI / PEOPLE'),el('h1',null,'芸人特集'),el('p','intro','舞台だけでは見えない、3組の素顔。好きなコンビを選んで、プロフィールや出演情報を読んでみよう。'));
 const grid=el('div','dir-grid');for(const a of Object.values(artists)){const card=link('',route(a.slug),'dir-card '+a.theme,false);card.append(el('span',null,'ISSUE '+a.issue+' / '+a.en),el('h2',null,a.name),el('p',null,a.headline),el('div','dir-action','特集を読む'));grid.append(card);}body.append(grid);shell.append(body);const f=el('footer','footer','非公式ファン向け特集。プロフィール情報は公式の公開資料を参照。');shell.append(f);bottom();
}
function hero(a){
 const s=el('section','hero'),top=el('div','hero-line');top.append(el('span',null,a.theme==='black'?'THE COMEDY EDITION':a.theme==='editorial'?'WARAI / PORTRAITS':'AFTER HOURS'),el('span',null,'ISSUE '+a.issue));s.append(top);
 const h=el('h1',null,a.name),en=el('p','en',a.theme==='editorial'?a.en:a.en+' / FEATURE');
 if(a.theme==='editorial')s.append(en,h);else s.append(h,en);
 const portrait=el('div','official-portrait');portrait.append(el('span','portrait-eyebrow','OFFICIAL PORTRAIT'),el('strong','portrait-title',a.en),link('公式プロフィール・写真を見る',a.profile,'portrait-cta'));s.append(portrait,el('p','photo-note','宣材写真は使用許諾済みの素材が用意できるまで、公式プロフィールでご覧ください。'));
 const cap=el('div','hero-caption');cap.append(el('h2',null,a.headline),el('p',null,a.lead));s.append(cap);
 const facts=el('div','facts');for(const [v,l] of [[a.formed,'コンビ結成'],['22期','NSC東京'],['2人','メンバー']]){const b=el('div');b.append(el('strong',null,v),el('span',null,l));facts.append(b);}s.append(facts);
 if(a.formedNote){const note=el('p','source-note',a.formedNote+' ');note.append(link('M-1公式','https://www.m-1gp.com/combi/4121.html'));s.append(note);}
 shell.append(s);
 const jump=el('nav','jump');jump.setAttribute('aria-label','ページ内の項目');for(const [key,name] of [['profile','人物図鑑'],['history','年表'],['watch','見る・聴く'],['schedule','出演予定'],['stories','エピソード']])jump.append(link(name,'#'+key,'',false));shell.append(jump);
}
function memberCard(m,i){
 const a=el('article','member'),head=el('div','member-head'),name=el('div');name.append(el('p','tag','MEMBER / 0'+(i+1)),el('h3',null,m.name),el('p','kana',m.kana));head.append(name,link('公式写真・詳細',m.profile,'member-profile-link'));a.append(head);
 const bio=el('dl','bio');for(const [k,v] of [['生年月日',fmtDate(m.birthday)],['出身',m.hometown],['身長・体重',m.height+'cm / '+m.weight+'kg'],['血液型・入門',m.blood+'型 / NSC東京22期']]){const b=el('div');b.append(el('dt',null,k),el('dd',null,v));bio.append(b);}a.append(bio);
 for(const [title,arr] of [['趣味',m.hobbies],['特技',m.skills]]){const ul=el('ul','chips');for(const v of arr)ul.append(el('li',null,v));a.append(el('h4','subhead',title),ul);}
 const d=el('div','deep');d.append(el('p','section-mark','人物メモ'),el('p',null,m.note),link('人物メモの出典',m.noteUrl));a.append(d,link('公式プロフィールを確認',m.profile));return a;
}
function renderHistory(a){
 const s=section('02','HISTORY','コンビの歩み','history','公式発表・劇場記録で確認した主な活動。掲載のない年は、確認でき次第追記できる構成。'),list=el('ol','timeline');
 for(const h of a.history){const li=el('li'),time=el('span','time',h.date),b=el('div');b.append(el('h3',null,h.title),el('p',null,h.body),link(h.source,h.url));li.append(time,b);list.append(li);}s.append(list);
}
function renderWatch(a){
 const s=section('03','WATCH & LISTEN','おすすめのネタ・YouTube・ラジオ','watch','公式の動画・番組への入口。リンク先で再生できるよ。'),cards=el('div','cards');
 for(const m of a.watch){const c=el('article','media-card');c.append(el('p','kind',m.kind),el('h3',null,m.title),el('p',null,m.body),link('公式ページを開く',m.url,'card-link'));cards.append(c);}s.append(cards,link('三組三聴でラジオを探す',href('radio/'),'card-link',false));
}
let scheduleMode='live',live=[],streams=[],limit=8,statusNode,eventsNode,moreButton,scheduleTabs=[];
function eventCard(e,mode){
 const li=el('li','event'),date=el('div','event-date',String(e.date).slice(5).replace('-','/'));
 date.append(el('small',null,e.startTime||'時刻未確認'));const b=el('div');b.append(el('h3',null,e.title));
 if(mode==='live'){
  b.append(el('p',null,e.venue));if(e.ticketStatus)b.append(el('p',null,e.ticketStatus));
  if(e.link)b.append(link(e.officialEventId||e.source==='theater'?'公演・チケット情報':'掲載元を確認',e.link,'textlink'));
  else b.append(el('p',null,'チケット詳細未確認'));
 }else{
  if(e.price)b.append(el('p',null,e.price));if(e.status)b.append(el('p',null,e.status));
  const sale=fmtDeadline(e.saleEndAt),view=fmtDeadline(e.archiveEnd);if(sale)b.append(el('p','deadline','販売期限：'+sale));if(view)b.append(el('p','deadline','見逃し：'+view));
  if(!sale)b.append(el('p',null,'販売終了日時は公式ページで確認'));
  if(e.link)b.append(link('配信詳細を確認',e.link,'textlink'));
 }li.append(date,b);return li;
}
function renderSchedule(){
 const source=scheduleMode==='live'?live:streams;
 scheduleTabs.forEach(b=>b.setAttribute('aria-selected',String(b.dataset.mode===scheduleMode)));
 eventsNode.replaceChildren(...source.slice(0,limit).map(e=>eventCard(e,scheduleMode)));
 if(!source.length)eventsNode.append(el('li','empty','現在表示できる予定はありません。公式プロフィールや公演カレンダーもご確認ください。'));
 moreButton.hidden=source.length<=limit;moreButton.textContent='さらに表示（残り'+Math.max(0,source.length-limit)+'件）';
}
function showSchedule(mode){if(!eventsNode)return;scheduleMode=mode;limit=8;renderSchedule();}
async function fetchJson(file){const u=new URL(file,root);u.searchParams.set('t',Date.now());const r=await fetch(u,{cache:'no-store'});if(!r.ok)throw new Error(file+' '+r.status);return r.json();}
let loading=false,lastLoad=0;
async function loadSchedule(a){
 if(loading)return;loading=true;statusNode.textContent='最新のカレンダーを読み込み中…';
 const files=['events.json','discovered_events.json','theater_events.json','manual_events.json','stream_events.json','external_stream_events.json'];
 const r=await Promise.allSettled(files.map(fetchJson)),values=r.map(x=>x.status==='fulfilled'?x.value:null),fails=r.map((x,i)=>x.status==='rejected'?files[i]:null).filter(Boolean);
 const manual=Array.isArray(values[3])?values[3]:values[3]?.events||[];
 live=selectLive(values.slice(0,4),a.id);
 const allStreams=[...(Array.isArray(values[4])?values[4]:values[4]?.events||[]),...(Array.isArray(values[5])?values[5]:values[5]?.events||[]),...manual.filter(x=>x.category==='stream')];
 streams=selectStream(allStreams,a.id);lastLoad=Date.now();loading=false;
 const checked=new Intl.DateTimeFormat('ja-JP',{timeZone:'Asia/Tokyo',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false}).format(new Date());
 statusNode.textContent=(preview?'プレビューの取得済みデータ':'既存カレンダーと連動')+'｜確認 '+checked+' JST'+(fails.length?'（一部データ取得不可）':'');
 renderSchedule();
}
function renderEvents(a){
 const s=section('04','LIVE & STREAM','直近の出演ライブ・配信','schedule','現在のワラいどっとこむ掲載情報から、このコンビの公演だけを表示。出演・販売状況はリンク先の公式情報が優先。');
 statusNode=el('p','schedule-status','読み込み中…');statusNode.setAttribute('role','status');
 const tabs=el('div','schedule-tabs');tabs.setAttribute('role','tablist');tabs.setAttribute('aria-label','出演情報の種類');
 for(const [mode,name] of [['live','会場ライブ'],['stream','販売中・視聴可能な配信']]){const b=el('button',null,name);b.type='button';b.dataset.mode=mode;b.setAttribute('role','tab');b.setAttribute('aria-controls','event-results');b.onclick=()=>showSchedule(mode);scheduleTabs.push(b);tabs.append(b);}
 eventsNode=el('ol','events');eventsNode.id='event-results';eventsNode.setAttribute('role','tabpanel');moreButton=el('button','more','さらに表示');moreButton.type='button';moreButton.hidden=true;moreButton.onclick=()=>{limit+=8;renderSchedule();};
 s.append(statusNode,tabs,eventsNode,moreButton,link('全件を公演カレンダーで見る',href('?performer='+a.id),'card-link',false));loadSchedule(a);
 document.addEventListener('visibilitychange',()=>{if(!document.hidden&&Date.now()-lastLoad>60000)loadSchedule(a);});setInterval(()=>{if(!document.hidden)loadSchedule(a);},5*60000);
}
function renderStories(a){
 const s=section('05','STORIES','本人が語ったエピソード','stories','公式記事や番組で確認した内容。動画は再生位置付きリンク、stand.fmは再生目安、記事には再生位置なし。話者が特定できない番組トークはその旨を表示。');
 const input=el('input','search');input.type='search';input.placeholder='エピソード・人物を検索';input.setAttribute('aria-label','エピソード検索');
 const results=el('div','cards');function draw(){
  const q=input.value.trim().toLowerCase(),data=a.stories.filter(e=>[e.person,e.title,e.body,e.source].join(' ').toLowerCase().includes(q));results.replaceChildren();
  for(const e of data){const c=el('article','story-card'),meta=el('div','story-meta');meta.append(el('span',null,e.person));if(e.time!==null&&e.time!==undefined)meta.append(el('span','stamp',timecode(e.time)));c.append(meta,el('h3',null,e.title),el('p',null,e.body),el('p','kind',e.source));
   if(e.playUrl)c.append(link(timecode(e.time)+'から動画を見る',e.playUrl,'card-link'));
   else if(e.time!=null)c.append(link('stand.fmで聴く（'+timecode(e.time)+'ごろへ移動）',e.url,'card-link'));
   else c.append(link('出典記事・公式説明を読む',e.url,'card-link'));
   results.append(c);
  }if(!data.length)results.append(el('p','empty','一致するエピソードがありません。'));
 }input.addEventListener('input',draw);s.append(input,results);draw();
}
if(artist){
 header(artist);hero(artist);
 const s=section('01','PROFILE','メンバープロフィール・人物図鑑','profile','所属事務所の公開プロフィールをもとに、趣味・特技と本人の活動を整理。');
 const members=el('div','members');artist.members.forEach((m,i)=>members.append(memberCard(m,i)));s.append(members);
 renderHistory(artist);renderWatch(artist);renderEvents(artist);renderStories(artist);
 const f=el('footer','footer');f.append(el('p',null,'ワラいどっとこむの非公式ファン向け特集。'),el('p',null,'公開資料の確認日：2026/12/31。新しい情報・訂正は出典を確認の上で更新。'),link('吉本興業公式プロフィール',artist.profile),el('p',null,'※宣材写真の直接掲載は行っていません。'));shell.append(f);bottom(artist);
}else{directory();}
