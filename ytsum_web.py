#!/usr/bin/env python3
import html
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

from youtube_summarizer import extract_video_id, fetch_transcript, run_gemini_summary

HOST = "127.0.0.1"
PORT = 8765


PAGE = """<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>YouTube Summarizer</title>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, sans-serif; max-width: 900px; margin: 32px auto; padding: 0 16px; }
    h1 { margin-bottom: 8px; }
    .hint { color: #555; margin-bottom: 18px; }
    textarea { width: 100%; min-height: 60px; padding: 10px; font-size: 15px; }
    button { margin-top: 10px; padding: 10px 14px; font-size: 15px; cursor: pointer; }
    .box { background: #f7f7f9; border: 1px solid #e1e1e6; border-radius: 10px; padding: 14px; white-space: pre-wrap; }
    .err { background: #fff1f1; border-color: #f1b3b3; }
  </style>
</head>
<body>
  <h1>🎬 YouTube Summarizer</h1>
  <div class="hint">Вставь ссылку на YouTube → нажми кнопку → получи саммари (7–10 тезисов).</div>
  <form method="post" action="/summarize">
    <textarea name="url" placeholder="https://www.youtube.com/watch?v=..."></textarea><br>
    <button type="submit">Сделать саммари</button>
  </form>
  __RESULT__
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    def _send_html(self, content: str):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(content.encode("utf-8"))

    def do_GET(self):
        self._send_html(PAGE.replace("__RESULT__", ""))

    def do_POST(self):
        if self.path != "/summarize":
            self.send_error(404)
            return

        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8", errors="ignore")
        form = parse_qs(body)
        url = (form.get("url") or [""])[0].strip()

        if not url:
            self._send_html(PAGE.replace("__RESULT__", '<div class="box err">Вставь ссылку на YouTube.</div>'))
            return

        try:
            vid = extract_video_id(url)
            transcript = fetch_transcript(vid, ["ru", "en", "uk", "pl"])
            if len(transcript) > 120000:
                transcript = transcript[:120000]
            summary = run_gemini_summary(transcript, vid)
            safe = html.escape(summary)
            self._send_html(PAGE.replace("__RESULT__", f'<h3>Результат</h3><div class="box">{safe}</div>'))
        except Exception as e:
            msg = html.escape(str(e))
            self._send_html(PAGE.replace("__RESULT__", f'<h3>Ошибка</h3><div class="box err">{msg}</div>'))


if __name__ == "__main__":
    print(f"Starting on http://{HOST}:{PORT}")
    HTTPServer((HOST, PORT), Handler).serve_forever()
