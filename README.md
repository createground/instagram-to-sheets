# Instagram → Claude Vision → Google Sheets

InstagramのURLを渡すだけで、AIが動画を見て内容を要約し、スプレッドシートに自動記録します。

---

## 必要なもの

- Python 3.11+
- ffmpeg（動画フレーム抽出）
- Anthropic APIキー
- Google サービスアカウント（Sheets書き込み用）

---

## セットアップ手順

### 1. ffmpeg のインストール

```bash
# Mac
brew install ffmpeg

# Ubuntu/Debian
sudo apt install ffmpeg
```

### 2. Python ライブラリのインストール

```bash
pip install -r requirements.txt
```

### 3. Google サービスアカウントの作成

1. [Google Cloud Console](https://console.cloud.google.com/) を開く
2. 新規プロジェクト作成 or 既存を選択
3. **APIとサービス** → **ライブラリ** で以下を有効化：
   - `Google Sheets API`
   - `Google Drive API`
4. **APIとサービス** → **認証情報** → **認証情報を作成** → **サービスアカウント**
5. サービスアカウントを作成後、**キー** タブ → **鍵を追加** → **JSON** でダウンロード
6. ダウンロードしたファイルを `credentials.json` にリネームして、このフォルダに置く

### 4. スプレッドシートの準備

1. Google Sheets で新しいスプレッドシートを作成
2. URLの `spreadsheets/d/XXXX/edit` の `XXXX` 部分をコピー（これがSPREADSHEET_ID）
3. スプレッドシートの **共有** → サービスアカウントのメールアドレスを追加（編集者権限）

> サービスアカウントのメールは `credentials.json` の `client_email` フィールドに書いてあります

### 5. 環境変数の設定

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
export SPREADSHEET_ID="あなたのスプレッドシートID"
export SHEET_NAME="Sheet1"           # タブ名（日本語可）
export GOOGLE_CREDENTIALS_PATH="credentials.json"
```

`.env` ファイルに書いておくと便利です：

```
ANTHROPIC_API_KEY=sk-ant-...
SPREADSHEET_ID=1aBcDeFgHiJkLmNoPqRsTuVwXyZ
SHEET_NAME=Sheet1
GOOGLE_CREDENTIALS_PATH=credentials.json
```

---

## 使い方

```bash
python main.py "https://www.instagram.com/reel/XXXXXXXXXX/"
```

### 実行例

```
🔗 URL: https://www.instagram.com/reel/XXXXXXXXXX/
──────────────────────────────────────────────────
📥 動画をダウンロード中...
🎞️  フレームを5枚抽出中...
🤖 Claude で内容を分析中...
📊 スプレッドシートに記録中...
──────────────────────────────────────────────────
✅ 完了！
📌 タイトル  : AIで業務効率化する方法
📝 要約     : 中小企業がAIツールを活用して業務を自動化する具体的な方法を解説...
🏷️  カテゴリ  : ビジネス / 教育的
📊 シート   : https://docs.google.com/spreadsheets/d/...
```

---

## スプレッドシートの列構成

| 日時 | URL | タイトル | 要約 | カテゴリ | 雰囲気 |
|------|-----|----------|------|----------|--------|
| 2025-04-15 10:00 | https://... | タイトル | 要約文 | ビジネス | 教育的 |

---

## Phase 2：LINEと連携する（オプション）

LINEにURLを送ったら自動実行したい場合：

1. **LINE Messaging API** でbotチャンネルを作成
2. GAS（Google Apps Script）でwebhookを受け取る
3. このスクリプトをサーバー（Railway / Render / VPS）にデプロイ
4. GASからAPIで呼び出す

→ 必要になったタイミングでClaude Codeに「Phase 2も作りたい」と伝えてください。

---

## トラブルシューティング

**yt-dlp でダウンロードできない**
- ログイン必須の投稿の場合は `--cookies-from-browser chrome` オプションが有効
- yt-dlpを最新版に更新: `pip install -U yt-dlp`

**認証エラー（Google Sheets）**
- サービスアカウントのメールがスプレッドシートに共有されているか確認
- Sheets APIとDrive APIが有効化されているか確認
