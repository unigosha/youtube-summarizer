# YouTube Summarizer (7–10 тезисов)

Готово: `youtube_summarizer.py`

## Что делает
- Принимает ссылку YouTube
- Тянет субтитры/транскрипт
- Делает короткий саммари на русском:
  - 1–2 предложения обзор
  - 7–10 ключевых поинтов
  - вердикт: смотреть/не смотреть/выборочно

## Запуск
```bash
python3 ~/\.openclaw/workspace/youtube_summarizer.py "https://www.youtube.com/watch?v=..."
```

## Опции
```bash
--langs ru,en,uk,pl      # приоритет языков субтитров
--model <gemini-model>   # например gemini-2.5-pro
--max-chars 120000       # лимит текста в модель
```

## Важно
Нужна авторизация Gemini CLI:
- либо `gemini` (интерактивный логин)
- либо API key в env (`GEMINI_API_KEY`)

Без субтитров у видео (или если они закрыты) саммари не получится.
