# Web Auto-Typer Bot

A desktop GUI + background browser bot (powered by Playwright) that types a list of text into any web page's input field on a repeating loop.

## How to Run

Double-click **`run_bot.bat`** or run from a terminal:

```powershell
cd C:\Users\darsh\.gemini\antigravity\scratch\web-auto-typer
.\.venv\Scripts\python.exe app.py
```

## Features

- **Target Page & Selector**: Enter any URL and the CSS selector of the text input field (e.g. `#message-input`, `textarea`, `input[name="q"]`).
- **Demo Page Included**: Click **Use Demo Page** to test against the included `demo_page.html` right away.
- **Delay Control**: Quick preset buttons (`1s`, `2s`, `5s`, `10s`, `30s`) or type any custom delay in seconds.
- **Text List Input Field**: Paste or type multiple lines (one entry per line) or load from a `.txt` file. Loops forever until you click **Stop Bot**.
- **Background Mode (Headless)**: Runs invisibly without stealing your mouse, keyboard, or focus.
- **Save Login Session**: Uncheck *Run in background* once to log into a site manually; your session is saved in `browser_profile/` so future headless runs stay logged in.
