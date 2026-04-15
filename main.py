#!/usr/bin/env python3
"""
Instagram → Claude Vision → Google Sheets
InstagramのURLを渡すと、動画をダウンロードしてAIで要約し、スプレッドシートに記録する
"""

import os
import sys
import subprocess
import tempfile
import base64
import json
import re
from datetime import datetime
from pathlib import Path

import anthropic
import gspread
from google.oauth2.service_account import Credentials


# ── 設定 ──────────────────────────────────────────────────────────────────────
SPREADSHEET_ID = os.environ.get("SPREADSHEET_ID", "")   # シートのID
SHEET_NAME     = os.environ.get("SHEET_NAME", "Sheet1")  # タブ名
CREDENTIALS    = os.environ.get("GOOGLE_CREDENTIALS_PATH", "credentials.json")
FRAME_COUNT    = 5   # 動画から抽出するフレーム数
MAX_SIZE_PX    = 768  # 画像リサイズの最大辺（px）
# ─────────────────────────────────────────────────────────────────────────────


def download_video(url: str, tmpdir: str) -> str:
    """yt-dlpでInstagram動画をダウンロードして動画ファイルのパスを返す"""
    output_path = os.path.join(tmpdir, "video.%(ext)s")
    cmd = [
        "yt-dlp",
        "--quiet",
        "--no-warnings",
        "-o", output_path,
        "--merge-output-format", "mp4",
        url,
    ]
    print("📥 動画をダウンロード中...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"yt-dlp エラー:\n{result.stderr}")

    # ダウンロードされたファイルを探す
    for f in Path(tmpdir).iterdir():
        if f.suffix in (".mp4", ".webm", ".mkv", ".mov"):
            return str(f)

    # 静止画（画像投稿）の場合
    for f in Path(tmpdir).iterdir():
        if f.suffix in (".jpg", ".jpeg", ".png", ".webp"):
            return str(f)

    raise FileNotFoundError("動画ファイルが見つかりませんでした")


def extract_frames(video_path: str, tmpdir: str, n: int = FRAME_COUNT) -> list[str]:
    """ffmpegで動画からn枚のフレームを均等に抽出してパスのリストを返す"""
    ext = Path(video_path).suffix.lower()

    # 静止画なら1枚だけ返す
    if ext in (".jpg", ".jpeg", ".png", ".webp"):
        print("🖼️  静止画投稿を検出")
        return [video_path]

    print(f"🎞️  フレームを{n}枚抽出中...")
    frames = []
    frame_dir = os.path.join(tmpdir, "frames")
    os.makedirs(frame_dir, exist_ok=True)

    # 動画の長さを取得
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", video_path],
        capture_output=True, text=True
    )
    try:
        duration = float(probe.stdout.strip())
    except ValueError:
        duration = 30.0  # フォールバック

    # 均等間隔でフレーム抽出
    interval = duration / (n + 1)
    for i in range(1, n + 1):
        ts = interval * i
        out = os.path.join(frame_dir, f"frame_{i:02d}.jpg")
        subprocess.run(
            ["ffmpeg", "-ss", str(ts), "-i", video_path,
             "-vframes", "1", "-vf", f"scale='min({MAX_SIZE_PX},iw)':'min({MAX_SIZE_PX},ih)':force_original_aspect_ratio=decrease",
             "-q:v", "3", out, "-y"],
            capture_output=True
        )
        if os.path.exists(out):
            frames.append(out)

    if not frames:
        raise RuntimeError("フレーム抽出に失敗しました")
    return frames


def encode_image(path: str) -> tuple[str, str]:
    """画像をbase64エンコード"""
    ext = Path(path).suffix.lower().lstrip(".")
    media_map = {"jpg": "image/jpeg", "jpeg": "image/jpeg",
                 "png": "image/png", "webp": "image/webp"}
    media_type = media_map.get(ext, "image/jpeg")
    with open(path, "rb") as f:
        return base64.standard_b64encode(f.read()).decode("utf-8"), media_type


def summarize_with_claude(frames: list[str], url: str) -> dict:
    """Claude Vision APIでフレームを分析して要約を返す"""
    print("🤖 Claude で内容を分析中...")
    client = anthropic.Anthropic()

    # フレームをmessageのcontentに変換
    content = []
    for i, frame_path in enumerate(frames):
        data, media_type = encode_image(frame_path)
        content.append({
            "type": "image",
            "source": {"type": "base64", "media_type": media_type, "data": data}
        })

    content.append({
        "type": "text",
        "text": (
            "これはInstagramの投稿（動画または画像）から抽出したフレームです。\n"
            "以下の情報をJSON形式で返してください（日本語で）：\n\n"
            "{\n"
            '  "title": "投稿内容を一言で表すタイトル（20字以内）",\n'
            '  "summary": "投稿の内容・ポイントを3〜5行で要約",\n'
            '  "category": "カテゴリ（例：料理, ビジネス, エンタメ, 旅行, ライフスタイル, etc.）",\n'
            '  "mood": "投稿の雰囲気（例：明るい, 教育的, ユーモア, etc.）"\n'
            "}\n\n"
            "JSONのみを返してください。説明文は不要です。"
        )
    })

    response = client.messages.create(
        model="claude-opus-4-5",
        max_tokens=1000,
        messages=[{"role": "user", "content": content}]
    )

    raw = response.content[0].text.strip()
    # JSONブロックの抽出（```json ... ``` に対応）
    match = re.search(r'\{.*\}', raw, re.DOTALL)
    if match:
        return json.loads(match.group())
    return {"title": "解析失敗", "summary": raw, "category": "", "mood": ""}


def write_to_sheets(url: str, result: dict) -> str:
    """Google Sheetsに1行追記してシートURLを返す"""
    print("📊 スプレッドシートに記録中...")
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds = Credentials.from_service_account_file(CREDENTIALS, scopes=scopes)
    gc = gspread.authorize(creds)
    sh = gc.open_by_key(SPREADSHEET_ID)
    ws = sh.worksheet(SHEET_NAME)

    # ヘッダーがなければ追加
    if ws.row_count == 0 or ws.acell("A1").value is None:
        ws.append_row(["日時", "URL", "タイトル", "要約", "カテゴリ", "雰囲気"],
                      value_input_option="USER_ENTERED")

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    ws.append_row(
        [now, url, result.get("title", ""), result.get("summary", ""),
         result.get("category", ""), result.get("mood", "")],
        value_input_option="USER_ENTERED"
    )

    sheet_url = f"https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}"
    return sheet_url


def process(url: str) -> None:
    """メイン処理"""
    print(f"\n🔗 URL: {url}\n{'─'*50}")

    with tempfile.TemporaryDirectory() as tmpdir:
        try:
            video_path = download_video(url, tmpdir)
            frames = extract_frames(video_path, tmpdir)
            result = summarize_with_claude(frames, url)
            sheet_url = write_to_sheets(url, result)

            print(f"\n{'─'*50}")
            print(f"✅ 完了！")
            print(f"📌 タイトル  : {result.get('title')}")
            print(f"📝 要約     : {result.get('summary')}")
            print(f"🏷️  カテゴリ  : {result.get('category')} / {result.get('mood')}")
            print(f"📊 シート   : {sheet_url}\n")

        except Exception as e:
            print(f"\n❌ エラー: {e}", file=sys.stderr)
            raise


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("使い方: python main.py <InstagramのURL>")
        sys.exit(1)

    url = sys.argv[1]
    if "instagram.com" not in url and "instagr.am" not in url:
        print("⚠️  InstagramのURLを指定してください")
        sys.exit(1)

    process(url)
