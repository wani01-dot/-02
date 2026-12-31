const B='https://profile.yoshimoto.co.jp/talent/';
const FM='https://magazine.fany.lol/';
const Y=id=>'https://www.youtube.com/watch?v='+id;
const ST=id=>'https://stand.fm/episodes/'+id;
const CH=id=>'https://stand.fm/channels/'+id;
const history=(date,title,body,source,url)=>({date,title,body,source,url});
const story=(person,title,body,source,url,time=null,playUrl=null)=>({person,title,body,source,url,time,playUrl});
const video=(kind,title,body,url)=>({kind,title,body,url});
const person=(name,kana,birthday,hometown,height,weight,blood,hobbies,skills,profile,note,noteUrl)=>({name,kana,birthday,hometown,height,weight,blood,hobbies,skills,profile:B+profile,note,noteUrl});
const shared=FM+'246363/';
const trioVideo=video('共演','博多モダン｜3組の同期スリーマン','ネタとコーナーの一部をFANYStudio公式で公開。',Y('cB82lhTtqOE'));
export const artists={
maison:{
id:'maison',slug:'maison',name:'めぞん',kana:'めぞん',en:'MEZON',theme:'black',issue:'01',formed:'2017.04',headline:'二人を知る、ということ。',lead:'人柄・コンビの歩み・これからの舞台。',profile:B+'8835',radio:'ねこ日記',radioUrl:CH('6667f701b3df4313860f5375'),
members:[
person('吉野おいなり君','よしのおいなりくん','1994-02-03','福岡県 北九州市',171,61,'A',['ダーツ','HIPHOP','漫画'],['即興ラップ'],'8837','子どもの頃に好きだった漫才師について、チュートリアルやブラックマヨネーズを挙げている。','https://news.mynavi.jp/premium/article/choices-8/'),
person('原一刻','はらいっこく','1994-07-22','宮崎県 宮崎市',178,63,'O',['野球','ゴルフ','料理'],['何度でも立ち上がること'],'8836','小学校高学年から中学初期の頃、トータルテンボスの漫才に憧れていたとインタビューで語った。','https://news.mynavi.jp/premium/article/choices-8/')
],
history:[
history('2017.04','めぞん結成','吉本興業・M-1公式プロフィールに記載の結成年月。2人ともNSC東京22期。','吉本興業',B+'8835'),
history('2022','ネタフェスティバル2022','神保町よしもと漫才劇場の公式動画でネタを公開。','劇場公式YouTube',Y('3BnZ7dc-H0k')),
history('2024','ネタフェスティバル2024','劇場ネタフェスティバルの漫才動画。','劇場公式YouTube',Y('PIoqj4uzXqA')),
history('2025.09.13','KOYABU SONIC 2025','板橋ハウスゆかりの3組で出演。','FANY Magazine',shared),
history('2025.12','M-1グランプリ 初決勝進出','初のファイナリストに。','FANY Magazine',FM+'270357/'),
history('2026.05.24','ルミネでの初単独ライブ','「吉野原ペアvs地獄の三人衆」。公式発表では初のルミネ単独として告知。','FANY Magazine',FM+'270357/'),
history('2026.12','M-1 2026 準決勝・敗者復活戦','公式M-1サイトの敗者復活戦Cブロックのめぞんネタ掲載。','M-1公式','https://www.m-1gp.com/')
],
watch:[
video('漫才','ネタフェスティバル2025','神保町よしもと漫才劇場公式。',Y('4mEprrfnTDo')),
video('漫才','ネタフェスティバル2024','劇場公式の漫才。',Y('PIoqj4uzXqA')),
video('YouTube','めぞん情報局','劇場公式ネタ動画の概要欄から案内されるコンビチャンネル。','https://bit.ly/3QK2C3u'),
video('ラジオ','ねこ日記','めぞんのstand.fm番組。',CH('6667f701b3df4313860f5375')),trioVideo],
stories:[
story('吉野おいなり君','マトリョーシカ傀儡界隈','言葉遊びと傀儡をめぐる会話。既存の三組三聴で音声確認済みの台詞位置。','ねこ日記 #102 恩者問題',ST('6a39ffc56c04eef639dd7f69'),3572),
story('吉野おいなり君','板橋ハウスの撮影スタイル','ボケ・ツッコミを別の言い方で捉えることや、同居生活の撮影の始まりを語る。','FANY Magazine 2021-08-30',FM+'5991/'),
story('原一刻','漫才師への憧れ','幼少期にM-1を見ていたこと、好きな漫才師を語った。','マイナビニュース 2026-05-18','https://news.mynavi.jp/premium/article/choices-8/'),
story('原一刻','初のルミネ単独に向けて','期待と緊張の中、観客に楽しんでもらうために取り組むとコメント。','FANY Magazine 2026-03-21',FM+'270357/')
]},
nansui:{
id:'nansui',slug:'nansui',name:'軟水',kana:'なんすい',en:'NANSUI',theme:'editorial',issue:'02',formed:'2017.04',headline:'それぞれの個性。',lead:'好きなこと、得意なこと、舞台のこと。',profile:B+'8902',radio:'軟水のグビビラジオ',radioUrl:CH('66322c10875ed51dcff6f192'),
members:[
person('大川内聡','おおかわうちさとし','1994-01-07','高知県',182,65,'B',['ポケモンカード','サッカー観戦','ドラマ'],['ポケモンカード','軽い料理','軽いマジック'],'8903','2026年のU-10優勝後、コント師として六本木の劇場を盛り上げたいと語っている。',FM+'282213/'),
person('つるまる','つるまる','1993-06-22','大阪府 堺市',175,87,'A',['サッカー','フットサル','ウイイレ','ラップ'],['ゴールキーパー','フリースタイルラップ','長く眠れる'],'8904','フリースタイルラップを特技とし、若手芸人HIPHOP同好会にも参加。',FM+'211920/')
],
formedNote:'吉本興業公式は2017年4月、M-1公式は2016年4月1日と記載。ここでは所属事務所の表記を採用し、差異を注記。',
history:[
history('2017.04','軟水結成（所属事務所表記）','M-1公式では2016年4月1日と表記。両資料で結成年に差異がある。','吉本興業 / M-1公式',B+'8902'),
history('2022','ネタフェスティバル2022','神保町の劇場公式チャンネルにコント動画公開。','劇場公式YouTube',Y('VrAeQJiwpaI')),
history('2023.01.27','4本4万ライブ','軟水主催の新ネタライブ。神保町よしもと漫才劇場の公演レポート一覧掲載。','劇場公式','https://jimbocho-manzaigekijyo.yoshimoto.co.jp/reports/?page=38'),
history('2024','キングオブコント 準々決勝','予選2回戦の合格発表で準々決勝進出。','KOC公式','https://archive.king-of-conte.com/2024/news/second-pass/index.html'),
history('2024.10.27','NHK新人お笑い大賞 本選','8組の本選出場者に選出。','FANY Magazine',FM+'192480/'),
history('2024','M-1グランプリ 準々決勝','吉本興業公式プロフィールの受賞歴記載。','吉本興業',B+'8902'),
history('2025.09.13','KOYABU SONIC 2025','めぞん、ピュートとともに出演。','FANY Magazine',shared),
history('2026.07.04','ROPPONGI CONTE CHAMPIONSHIP U-10 優勝','23組によるコントバトルを制し、単独ライブ開催権などを獲得。','FANY Magazine',FM+'282213/'),
history('2026.12.29','火曜がっちゃんこ #39 公開','ABCラジオの公式アーカイブ。マリーマリーと軟水が出演。','ABC公式YouTube',Y('4JN_WK1yt2E'))
],
watch:[video('コント','ネタフェスティバル2022','神保町よしもと漫才劇場公式のネタ。',Y('VrAeQJiwpaI')),video('YouTube','軟水のグビビchannel','コンビの公式チャンネル。','https://www.youtube.com/channel/UCq4MYOAxP3s2J8jzzbgahxw'),video('ラジオ','軟水のグビビラジオ','stand.fmの番組ページ。',CH('66322c10875ed51dcff6f192')),video('ラジオ・動画','火曜がっちゃんこ #39','マリーマリー×軟水のABC公式動画。',Y('4JN_WK1yt2E')),trioVideo],
stories:[
story('軟水（番組内トーク）','決勝当日の過ごし方','M-1の優勝者予想と決勝を迎える日の話。公式概要欄のチャプター位置。','グビビラジオ #197',Y('6ktUt0PPvlU'),290,Y('6ktUt0PPvlU')+'&t=290s'),
story('軟水（番組内トーク）','22期同期ライブの反省会','同期ライブを振り返るトーク。公式チャプターの開始位置。','グビビラジオ #199',Y('JBYFMTmPo1w'),1200,Y('JBYFMTmPo1w')+'&t=1200s'),
story('大川内聡','U-10優勝のあと','10年目でトリを務めて勝った時の気持ちや、六本木の舞台への思いを語った。','FANY Magazine 2026-07-10',FM+'282213/'),
story('つるまる','相方と新ネタライブ','2021年、YouTubeで収益が出たことをきっかけに、相方の家賃を支払ってネタを書いてもらう新ネタライブを始めたと説明。','FANY Magazine 2021-08-30',FM+'5991/')
]},
pyuto:{
id:'pyuto',slug:'pyuto',name:'ピュート',kana:'ぴゅーと',en:'PUYUTO',theme:'midnight',issue:'03',formed:'2019.05',headline:'舞台の外側、二人の素顔。',lead:'プロフィールから、気になる出演情報へ。',profile:B+'8773',radio:'ピュートの健康放送',radioUrl:CH('6a3900eaf16ae5c2da4b4c6e'),
members:[
person('ポイント','ぽいんと','1991-10-29','広島県 福山市',172,56,'O',['人狼ゲーム','デジモンカード','日向坂46'],['耳をペットボトルのキャップに収納'],'8774','ボードゲームがコンビのYouTubeのテーマにもなっている。公式プロフィールには人狼ゲームも趣味として掲載。','https://www.youtube.com/channel/UCOul4Bn9hwDgQj_AapQjJyA'),
person('竹内智也','たけうちともや','1995-01-06','愛知県 名古屋市',175,60,'O',['健康','美容','ゲーム','漫画'],['パルクール（約3か月）','同じイントネーションで言葉を言う'],'8775','2021年のインタビューでは、コロナ禍に芸人同士で話す機会を求めてルームシェアを始めたと説明。健康放送には竹内日記のコーナーがある。',FM+'5991/')
],
history:[
history('2019.05','ピュート結成','所属事務所の公式プロフィール。2人はNSC東京22期。','吉本興業',B+'8773'),
history('2022','キングオブコント 準々決勝','2回戦合格者として発表。','KOC公式','https://archive.king-of-conte.com/2022/news/y2-passlist/'),
history('2023','キングオブコント 準々決勝','2年連続の進出を公式合格発表で確認。','KOC公式','https://archive.king-of-conte.com/2023/news/2nd-pass/index.html'),
history('2024','キングオブコント 準々決勝','予選2回戦合格。','KOC公式','https://archive.king-of-conte.com/2024/news/second-pass/index.html'),
history('2025.09.13','KOYABU SONIC 2025','めぞん、軟水とともに出演。','FANY Magazine',shared),
history('2026.07.04','ROPPONGI CONTE CHAMPIONSHIP U-10 2位','23組のコントバトルで準優勝。','FANY Magazine',FM+'282213/'),
history('2026.11.07','ピュっ本木コントライブNEXT！','六本木シアターのコントライブ、公演情報。','FANYチケット','https://ticket.fany.lol/event/detail/21667')
],
watch:[video('コント','外来種','コンビ結成初期にできたネタと公式動画概要欄に紹介。',Y('0_u_3Kp3Jts')),video('コント','ネタフェスティバル2024','劇場公式ネタ動画。',Y('R8dKNeY35-g')),video('YouTube','ピュートのボードゲームチャンネル','コンビの公式YouTube。','https://www.youtube.com/channel/UCOul4Bn9hwDgQj_AapQjJyA'),video('ラジオ','ピュートの健康放送','stand.fmの番組ページ。',CH('6a3900eaf16ae5c2da4b4c6e')),trioVideo],
stories:[
story('竹内智也','竹内日記','健康放送の本人の日記コーナー。公式動画概要欄で開始位置を確認。','ピュートの健康放送 #24',Y('bxh5g43Z_vs'),610,Y('bxh5g43Z_vs')+'&t=610s'),
story('ピュート（番組内トーク）','健康カルタづくり','健康に関するカルタを作るコーナー。公式チャプターの開始位置。','ピュートの健康放送 #22',Y('V0IPgdyCg0Y'),573,Y('V0IPgdyCg0Y')+'&t=573s'),
story('竹内智也','ルームシェアを始めたきっかけ','人と会う機会が減った時期、芸人同士で話す機会を増やしたかったと説明。','FANY Magazine 2021-08-30',FM+'5991/'),
story('コンビ（動画概要欄）','結成初期のコント「外来種」','結成して初期に生まれたネタだと本人たちの公式チャンネル概要欄に説明。','ピュート公式YouTube',Y('0_u_3Kp3Jts'))
]}
};
