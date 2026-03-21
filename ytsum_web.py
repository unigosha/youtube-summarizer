#!/usr/bin/env python3
import html
import re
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
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;700;800&display=swap" rel="stylesheet">
  <style>
    :root {
      --yt-red: #ff0033;
      --yt-dark: #0f0f0f;
      --yt-card: #1a1a1a;
      --yt-soft: #272727;
      --txt: #f1f1f1;
      --muted: #aaaaaa;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: Inter, -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, sans-serif;
      background: radial-gradient(900px 500px at 20% -20%, #2d0b12, transparent), var(--yt-dark);
      color: var(--txt);
    }
    .wrap { max-width: 980px; margin: 28px auto; padding: 0 16px 36px; }
    .top {
      display: flex; align-items: center; gap: 12px;
      margin-bottom: 10px;
    }
    .logo {
      width: 42px; height: 30px; border-radius: 8px;
      background: var(--yt-red); display: inline-flex; align-items: center; justify-content: center;
      box-shadow: 0 8px 24px rgba(255, 0, 51, .35);
    }
    .logo:before {
      content: "";
      display: block;
      width: 0; height: 0;
      border-top: 7px solid transparent;
      border-bottom: 7px solid transparent;
      border-left: 11px solid white;
      margin-left: 2px;
    }
    h1 { margin: 0; font-size: 28px; font-weight: 800; letter-spacing: -.01em; }
    .sub { color: var(--muted); margin: 8px 0 18px; }

    .panel {
      background: linear-gradient(180deg, #1b1b1b, #151515);
      border: 1px solid #2c2c2c;
      border-radius: 16px;
      padding: 16px;
      box-shadow: 0 12px 35px rgba(0,0,0,.35);
    }
    textarea {
      width: 100%; min-height: 72px; resize: vertical;
      border: 1px solid #3a3a3a; border-radius: 12px;
      background: #0f0f0f; color: #fff;
      padding: 12px 14px; font-size: 15px;
      outline: none;
    }
    textarea:focus { border-color: var(--yt-red); box-shadow: 0 0 0 3px rgba(255,0,51,.2); }
    .row { display: flex; gap: 10px; align-items: center; margin-top: 12px; }
    button {
      border: 0; background: var(--yt-red); color: white;
      border-radius: 999px; padding: 10px 16px; font-weight: 700; cursor: pointer;
    }
    button:hover { filter: brightness(1.05); }

    .result { margin-top: 18px; display: grid; gap: 12px; }
    .card {
      background: var(--yt-card);
      border: 1px solid #2a2a2a;
      border-radius: 14px;
      padding: 14px;
    }
    .title { font-weight: 800; margin: 0 0 8px; font-size: 15px; color: #fff; }
    .overview { color: #e8e8e8; line-height: 1.55; }
    ol { margin: 0; padding-left: 20px; }
    li { margin: 8px 0; color: #e8e8e8; line-height: 1.45; }
    .badge {
      display: inline-flex; align-items: center; gap: 8px;
      background: #222; border: 1px solid #333;
      border-radius: 999px; padding: 8px 12px; font-weight: 700;
    }
    .ok { color: #52d273; }
    .meh { color: #ffd166; }
    .no { color: #ff6b6b; }
    .err {
      background: #2a1316; border-color: #5b1f2a;
      color: #ffd7dd;
    }
    .video-id { color: #8d8d8d; font-size: 12px; margin-top: 2px; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="top">
      <div class="logo" aria-hidden="true"></div>
      <h1>YouTube Summarizer</h1>
    </div>
    <div class="sub">Вставь ссылку → нажми кнопку → получи аккуратный разбор на русском (7–10 тезисов).</div>

    <div class="panel">
      <form method="post" action="/summarize">
        <textarea name="url" placeholder="https://www.youtube.com/watch?v=..."></textarea>
        <div class="row">
          <button type="submit">Сделать саммари</button>
        </div>
      </form>
    </div>

    __RESULT__
  </div>
</body>
</html>"""


def render_summary_html(summary: str, video_id: str) -> str:
    text = summary.strip()

    # Try to split sections heuristically
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    overview = lines[0] if lines else ""

    bullet_lines = []
    verdict = ""
    verdict_reason = ""

    in_bullets = False
    for l in lines[1:]:
        low = l.lower()
        if "ключев" in low and ("тезис" in low or "поинт" in low):
            in_bullets = True
            continue
        if "вердикт" in low:
            in_bullets = False
            v = re.sub(r"^\*\*?вердикт:?\*\*?", "", l, flags=re.I).strip(" :*-_")
            verdict = v or verdict
            continue

        if in_bullets or re.match(r"^(\d+[\).]|[-•])\s+", l):
            cleaned = re.sub(r"^(\d+[\).]|[-•])\s+", "", l).strip()
            bullet_lines.append(cleaned)
        elif verdict and not verdict_reason:
            verdict_reason = l

    if not bullet_lines:
        # fallback: split into sentence points
        sents = re.split(r"(?<=[.!?])\s+", text)
        bullet_lines = [s.strip() for s in sents if len(s.strip()) > 25][:8]

    if not verdict:
        m = re.search(r"(Смотреть выборочно|Смотреть|Не смотреть)", text, flags=re.I)
        if m:
            verdict = m.group(1)

    verdict_class = "meh"
    if re.search(r"не смотреть", verdict, flags=re.I):
        verdict_class = "no"
    elif re.search(r"смотреть\b", verdict, flags=re.I):
        verdict_class = "ok"

    points_html = "".join(f"<li>{html.escape(p)}</li>" for p in bullet_lines[:10])
    overview_html = html.escape(overview or "Готово. Саммари сформировано.")
    verdict_html = html.escape(verdict or "Смотреть выборочно")
    reason_html = html.escape(verdict_reason)

    extra_reason = f"<div style='margin-top:8px;color:#d6d6d6'>{reason_html}</div>" if reason_html else ""

    return f"""
    <div class="result">
      <div class="video-id">Video ID: {html.escape(video_id)}</div>
      <div class="card">
        <div class="title">Коротко о видео</div>
        <div class="overview">{overview_html}</div>
      </div>
      <div class="card">
        <div class="title">7–10 ключевых тезисов</div>
        <ol>{points_html}</ol>
      </div>
      <div class="card">
        <div class="title">Вердикт</div>
        <div class="badge {verdict_class}">{verdict_html}</div>
        {extra_reason}
      </div>
    </div>
    """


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
            self._send_html(PAGE.replace("__RESULT__", '<div class="result"><div class="card err">Вставь ссылку на YouTube.</div></div>'))
            return

        try:
            vid = extract_video_id(url)
            transcript = fetch_transcript(vid, ["ru", "en", "uk", "pl"])
            if len(transcript) > 120000:
                transcript = transcript[:120000]
            summary = run_gemini_summary(transcript, vid)
            rendered = render_summary_html(summary, vid)
            self._send_html(PAGE.replace("__RESULT__", rendered))
        except Exception as e:
            msg = html.escape(str(e))
            self._send_html(PAGE.replace("__RESULT__", f'<div class="result"><div class="card err"><b>Ошибка</b><br>{msg}</div></div>'))


if __name__ == "__main__":
    print(f"Starting on http://{HOST}:{PORT}")
    HTTPServer((HOST, PORT), Handler).serve_forever()
