# 芸人出演情報オートカレンダー

FANYチケットを5分おきに検索し、登録した出演者の出演情報を自動でカレンダーへ反映します。
さらに「軟水」など指定した出演者の新規公演だけLINEへ通知します。

## 仕組み

FANYチケット
→ GitHub Actions（5分おきに実行）
→ 出演者名で検索
→ 公演詳細ページで出演者名を確認
→ 日付・公演名・会場・開演時刻・URLを抽出
→ data/events.jsonへ保存
→ GitHub Pagesのカレンダーが表示
→ 新規公演だけLINE Messaging APIで通知

FANYの検索ページには「出演者/公演名/会場名」の検索欄があり、検索結果には公演日、会場、出演者が掲載されています。
また公演詳細ページには日時・会場名・出演者の項目があります。

## 重要

FANYに公式APIが公開されていることを確認できていないため、この版は公開HTMLを取得して解析する方式です。
サイトのHTML構造が変更された場合はスクレイパーの修正が必要です。
アクセス頻度を5分間隔にしていますが、GitHub Actionsのscheduled workflowは実行時刻が遅延する場合があります。「必ず5分以内」を保証する仕組みではありません。

## 1. GitHubへアップロード

このフォルダをそのまま新規GitHubリポジトリへアップロードしてください。

## 2. 追跡する芸人

`config/performers.json`を編集します。

例:
- ドンデコルテ
- CITY
- 素敵じゃないか
- 軟水

`notify: true`はメモ用で、実際の通知対象は`notification.performer_ids`です。

## 3. LINE通知

LINE Notifyは2025年3月31日に終了しているため、Messaging APIを使用します。

GitHubリポジトリの Settings → Secrets and variables → Actions → New repository secret から以下を登録:

- `LINE_CHANNEL_ACCESS_TOKEN`
- `LINE_TO`

LINE_CHANNEL_ACCESS_TOKEN:
LINE DevelopersでMessaging APIチャネルを作成し、チャネルアクセストークンを発行。

LINE_TO:
通知先のLINE user ID、または公式アカウントが参加しているグループのID。

自分へ送る場合は、LINE公式アカウントを友だち追加し、LINE Developersコンソールの「あなたのユーザーID」を確認する方法があります。
WebhookからuserIdを取得する方法もあります。

## 4. GitHub Pages

Settings → Pages → Deploy from a branch → main / root を選択。

公開URLの末尾を `/app/` にするとカレンダーが表示されます。
例:
https://USERNAME.github.io/REPOSITORY/app/

## 5. GitHub Actions

Actionsタブでworkflowが有効になっていることを確認。
最初は「Run workflow」で手動実行して、スクレイピング結果を確認するのがおすすめです。

## 6. ローカルテスト

Python 3.12以上:

pip install -r requirements.txt
python scraper.py

`data/events.new.json`が生成されます。

## 今後の拡張候補

- FANY以外の劇場・チケットサイト
- 出演者をWEB画面から追加できる管理画面
- 「軟水だけ」「東京だけ」などの通知条件
- LINEで「今月の軟水」と送ると一覧を返すBot
- 公演追加だけでなく出演者変更・公演中止も通知
- Supabase/FirebaseによるクラウドDB化

## 月間一覧と過去公演検索

「月間一覧」では年月と出演者を切り替えられます。「ライブを検索」は月間一覧に表示される過去公演と通常の公演データを対象に、空白で区切った全キーワードを照合します。検索ボタンまたはEnterで確定した語句は端末内に最大15件保存され、検索画面から消去できます。

`python3 collect_archive.py --history-ref origin/main` は、既存リポジトリのチケット取得履歴に残る過去公演のうち、出演者欄で対象を確認できるレコードを `archive_events.json` にまとめます。公開ページからの追加取得は明示的な `--hashigo` を指定した場合のみ行い、robots.txtを取得できない場合は停止します。アーカイブは月間一覧と検索専用で、LINE通知の入力や通常の公演データには取り込みません。

## メディア

メディア欄では公開タイトル、掲載日、掲載元、分類、出演者と元記事URLを表示します。本文や画像は取り込みません。利用を確認したサムネイルのURLだけを管理者が登録できます。

管理者は GitHub Actions の **Collect and manage media** を開き、`main` で `manual` を選び、元記事URLと確認済みの項目を入力します。`backfill` は過去分、`collect` は通常取得です。過去分と手動追加は通知せず、通常取得で確認した新着だけが既存同期のLINE無料枠と送信履歴を共用します。お気に入りはブラウザー内に保存します。

劇場公式サイトの過去情報は `python theater_archive.py --limit-per-theater 125` で追加収集できます。robots.txt が案内するサイトマップとニュース・公演レポート一覧から記事を探索し、記事本文の出演者情報と公開日を照合します。アーカイブには、レポート内で開催日・開演時刻・公演名・出演者を一つの公演に紐付けられたものを追加します。このコマンドの追加分には新着通知用の情報を記録しません。
`python archive_ticket_sources.py` はTIGETとTicketDiveの公開検索・掲載ページから、確認できた過去公演だけをアーカイブに追加します。チケットサイトの過去ページが公開検索に出ない場合は、既存の履歴をそのまま維持します。

### ラジオ・フライヤーの追加

「Collect and manage media」の `radio` または `flyer` を管理者が手動実行し、`reviewed_entry` に確認済みのJSONを入力します。公演の5分取得と分離し、3時間ごとのメディア取得時に公開ラジオ情報と画像ライセンスを確認します。`backfill` は過去分の調査に使えます。

- ラジオの必須項目は `episodeId`（放送元の固定ID）、`title`、`station`、`cast`（出演者名の配列）、`kind`（放送／再放送／アーカイブ公開）、`airAt`、`sourceUrl` です。`appearance`、`endAt`、`listenUrl`、`listenUntil` を追加できます。日本の深夜表記は `YYYY-MM-DD 25:30` の形式で入力できます。放送日時が決まっていない音声配信は、公開後にメディアとして登録します。
- フライヤーの必須項目は `title`、`date`、`startTime`、`venue`、`performers`（既存の出演者IDの配列）、`publisher`、`eventUrl`、`sourceUrl`、`imageUrl`、`permission`、`permissionUrl` です。画像の表示・埋め込み条件を確認し、必要なクレジットは `credit` に記載してください。同じ公演の2枚目以降は別の画像URLで追加できます。
- ラジオの取得元は `supplemental_sources.json` に登録します。放送元公式ページの `BroadcastEvent`、公開RSS、公式ページから案内される同一サイトのRSSを使います。RSSの公開日は放送日時として扱いません。

- stand.fmの固定チャンネル、更新曜日・時刻は `radio-programs.json` で管理します。曜日は日曜が0、時刻は日本時間です。番組の個別変更は `exceptions` に日付をキーとして追加し、`status` に「休止」または「延期」、移動先が確定した場合は `airAt` に時刻付きISO表記を指定します。自動の更新予定は掲載のみでLINE通知の対象外です。
- `python supplemental_catalog.py standfm` で4チャンネルを確認できます。チャンネルページから案内された公開RSS、エピソード、次ページをたどります。初回取り込みは通知せず、その後に取得した新着エピソードの公開だけを通知します。
- 独立フライヤーを手動追加する場合、`eventUrl`、`startTime`、`venue` は省略できます。画像利用の確認ができない場合は `linkOnly: true` を指定してください。画像URLを登録してもページ上では読み込まず、告知元へのリンクを掲載します。
