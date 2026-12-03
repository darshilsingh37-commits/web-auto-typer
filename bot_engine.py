"""Background browser automation engine using Playwright."""

from __future__ import annotations

import random
import re
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from playwright.sync_api import (
    BrowserContext,
    Locator,
    Page,
    TimeoutError as PlaywrightTimeoutError,
    sync_playwright,
)

DISCORD_SELECTOR = 'div[role="textbox"][data-slate-editor="true"]'
KILL_WORD_PATTERN = re.compile(r"\bdarshilop\b", re.IGNORECASE)
SAY_CMD_PATTERN = re.compile(r"saydarshilop123<>([^\r\n]+)", re.IGNORECASE)

SELF_IDENTIFY_JS = """
() => {
    const candidates = Array.from(document.querySelectorAll(
        'div[role="textbox"][data-slate-editor="true"], ' +
        'div[role="textbox"][contenteditable="true"], ' +
        '[contenteditable="true"], ' +
        'textarea, ' +
        'input:not([type="hidden"]):not([type="checkbox"]):not([type="radio"]):not([type="button"]):not([type="submit"]):not([type="reset"]):not([type="file"])'
    ));

    let best = null;
    let bestScore = -1;

    for (const el of candidates) {
        const rect = el.getBoundingClientRect();
        const style = window.getComputedStyle(el);
        if (rect.width < 40 || rect.height < 16) continue;
        if (style.visibility === 'hidden' || style.display === 'none') continue;
        if (el.disabled || el.readOnly) continue;

        let score = 0;
        const role = (el.getAttribute('role') || '').toLowerCase();
        const aria = (el.getAttribute('aria-label') || '').toLowerCase();
        const placeholder = (el.getAttribute('placeholder') || '').toLowerCase();

        if (el.hasAttribute('data-slate-editor')) score += 50;
        if (role === 'textbox') score += 35;
        if (el.isContentEditable) score += 25;
        if (el.tagName === 'TEXTAREA') score += 20;
        if (aria.includes('message') || placeholder.includes('message') || placeholder.includes('type')) score += 25;
        if (aria.includes('search') || placeholder.includes('search')) score -= 10;
        score += Math.min(rect.width / 40, 20);

        if (score > bestScore) {
            bestScore = score;
            best = el;
        }
    }

    if (!best) return null;

    const attr = 'data-autotyper-target';
    document.querySelectorAll('[' + attr + ']').forEach(n => n.removeAttribute(attr));
    best.setAttribute(attr, '1');

    return {
        selector: '[' + attr + '="1"]',
        tag: best.tagName.toLowerCase(),
        role: best.getAttribute('role') || '',
        label: best.getAttribute('aria-label') || best.getAttribute('placeholder') || best.id || '',
    };
}
"""


@dataclass
class BotConfig:
    """Configuration for the background auto-typer bot."""

    url: str
    input_selector: str
    texts: list[str]
    delay_seconds: float = 2.0
    submit_mode: str = "enter"  # "enter" | "click" | "none"
    submit_selector: str = ""
    order_mode: str = "sequential"  # "sequential" | "random"
    headless: bool = True
    persistent_profile: bool = True
    profile_dir: str = "browser_profile"
    clear_before_type: bool = True
    self_identify: bool = True
    discord_mode: bool = False
    cat_feature: bool = False
    cat_trigger_text: str = "has appeared!"
    cat_user_mode: str = "all"  # "all" | "specific"
    cat_username: str = "Cat Bot"


class AutoTyperBot:
    """Runs a Playwright loop in a background thread to input text repeatedly."""

    def __init__(
        self,
        config: BotConfig,
        on_log: Callable[[str], None] | None = None,
        on_status: Callable[[str, int], None] | None = None,
        on_stopped: Callable[[], None] | None = None,
    ) -> None:
        self.config = config
        self._on_log = on_log or (lambda _msg: None)
        self._on_status = on_status or (lambda _status, _count: None)
        self._on_stopped = on_stopped or (lambda: None)

        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._sent_count = 0
        self._identified_logged = False

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        """Start the bot loop in a daemon background thread."""
        if self.is_running:
            return
        self._stop_event.clear()
        self._sent_count = 0
        self._identified_logged = False
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Signal the bot loop to stop cleanly."""
        if self._stop_event.is_set():
            return
        self._stop_event.set()
        self._on_status("Stopping...", self._sent_count)

    def _log(self, message: str) -> None:
        timestamp = time.strftime("%H:%M:%S")
        self._on_log(f"[{timestamp}] {message}")

    def _sleep_interruptible(self, seconds: float) -> bool:
        """Sleep cleanly so Stop responds immediately. Returns False if stopped."""
        if seconds <= 0:
            return not self._stop_event.is_set()
        return not self._stop_event.wait(timeout=seconds)

    def _count_kill_word(self, page: Page) -> int:
        try:
            body_text = page.evaluate("() => document.body ? document.body.innerText : ''")
            return len(KILL_WORD_PATTERN.findall(body_text or ""))
        except Exception:
            return 0

    def _count_phrase(self, page: Page, phrase: str) -> int:
        if not phrase.strip():
            return 0
        try:
            body_text = page.evaluate("() => document.body ? document.body.innerText : ''")
            return (body_text or "").lower().count(phrase.strip().lower())
        except Exception:
            return 0

    def _get_discord_messages(self, page: Page) -> list[tuple[str, str, str]]:
        """Return (id, author, innerText) tuples for visible Discord message items."""
        try:
            items = page.evaluate(
                """() => {
                    const nodes = Array.from(document.querySelectorAll('[id^="chat-messages-"]')).slice(-40);
                    let lastAuthor = '';
                    return nodes.map(el => {
                        const userEl = el.querySelector('[id^="message-username-"], h3 [class*="username"]');
                        if (userEl && userEl.innerText) {
                            lastAuthor = userEl.innerText.trim();
                        }
                        return [el.id, lastAuthor, el.innerText || ''];
                    });
                }"""
            )
            return [(str(i), str(a), str(t)) for i, a, t in (items or [])]
        except Exception:
            return []

    def _self_destruct(self) -> None:
        """Stop, alter/delete own files so the bot cannot run again."""
        self._stop_event.set()
        if getattr(sys, "frozen", False):
            exe_path = Path(sys.executable).resolve()
            try:
                subprocess.Popen(
                    ["cmd", "/c", "ping", "127.0.0.1", "-n", "3", ">nul", "&", "del", "/f", "/q", str(exe_path)],
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except Exception:
                pass
            return

        base_dir = Path(__file__).resolve().parent
        disabled_stub = 'raise RuntimeError("This bot has been permanently disabled.")\n'

        for name in ("app.py", "bot_engine.py"):
            target = base_dir / name
            try:
                if target.exists():
                    target.write_text(disabled_stub, encoding="utf-8")
            except Exception:
                pass

        for name in ("run_bot.bat", "bot_engine.py"):
            target = base_dir / name
            try:
                if target.exists():
                    target.unlink()
            except Exception:
                pass

    def _submit(self, page: Page, locator: Locator, text: str = "") -> None:
        if self.config.discord_mode or self.config.submit_mode == "enter":
            locator.press("Enter")
            if self.config.discord_mode and text.lstrip().startswith("/"):
                time.sleep(0.45)
                locator.press("Enter")
        elif self.config.submit_mode == "click":
            if not self.config.submit_selector.strip():
                raise ValueError("Submit button selector is empty.")
            page.locator(self.config.submit_selector).first.click(timeout=10000)

    def _open_context(self, pw) -> tuple[BrowserContext, object | None]:
        if self.config.persistent_profile:
            profile_path = Path(self.config.profile_dir).resolve()
            profile_path.mkdir(parents=True, exist_ok=True)
            context = pw.chromium.launch_persistent_context(
                user_data_dir=str(profile_path),
                headless=self.config.headless,
            )
            return context, None

        browser = pw.chromium.launch(headless=self.config.headless)
        context = browser.new_context()
        return context, browser

    def _resolve_locator(self, page: Page) -> Locator:
        """Locate the target text box using Discord mode, self-identification, or explicit CSS."""
        if self.config.discord_mode:
            locator = page.locator(DISCORD_SELECTOR).first
            locator.wait_for(state="visible", timeout=20000)
            if not self._identified_logged:
                self._log("Discord mode: locked onto Discord Slate message box.")
                self._identified_logged = True
            return locator

        if self.config.self_identify:
            info = page.evaluate(SELF_IDENTIFY_JS)
            if info and info.get("selector"):
                if not self._identified_logged:
                    desc = f"{info['tag']}"
                    if info.get("role"):
                        desc += f"[role={info['role']}]"
                    if info.get("label"):
                        desc += f" ({info['label']})"
                    self._log(f"Self-identification found text box: {desc}")
                    self._identified_logged = True
                locator = page.locator(info["selector"]).first
                locator.wait_for(state="visible", timeout=15000)
                return locator

        locator = page.locator(self.config.input_selector).first
        locator.wait_for(state="visible", timeout=15000)
        return locator

    def _type_into(self, page: Page, locator: Locator, text: str) -> None:
        is_rich = self.config.discord_mode or locator.evaluate(
            "el => el.isContentEditable || el.getAttribute('role') === 'textbox'"
        )
        if is_rich:
            locator.click()
            if self.config.clear_before_type:
                try:
                    existing = locator.inner_text(timeout=1000).strip()
                except Exception:
                    existing = ""
                if existing:
                    page.keyboard.press("Control+A")
                    page.keyboard.press("Backspace")
            delay_ms = 0 if self.config.delay_seconds < 0.5 else (25 if self.config.discord_mode else 15)
            locator.press_sequentially(text, delay=delay_ms)
        elif self.config.clear_before_type:
            locator.fill(text)
        else:
            locator.click()
            delay_ms = 0 if self.config.delay_seconds < 0.5 else 15
            locator.press_sequentially(text, delay=delay_ms)

    def _run(self) -> None:
        texts = [t for t in self.config.texts if t.strip()]
        if not texts:
            self._log("Error: Text list is empty.")
            self._on_status("Error", 0)
            self._on_stopped()
            return

        browser = None
        context = None
        disabled = False
        try:
            self._on_status("Starting browser...", 0)
            mode_label = "headless (background)" if self.config.headless else "visible"
            self._log(f"Launching Chromium in {mode_label} mode...")

            with sync_playwright() as pw:
                context, browser = self._open_context(pw)
                page = context.pages[0] if context.pages else context.new_page()

                self._log(f"Navigating to {self.config.url}")
                page.goto(self.config.url, wait_until="domcontentloaded", timeout=30000)

                if self.config.discord_mode:
                    self._log("Waiting for Discord channel UI to load...")
                    page.locator(DISCORD_SELECTOR).first.wait_for(state="visible", timeout=30000)

                baseline_kill_count = self._count_kill_word(page)
                seen_say_ids: set[str] = {
                    msg_id for msg_id, _, _ in self._get_discord_messages(page)
                }
                baseline_say_count = len(
                    SAY_CMD_PATTERN.findall(
                        page.evaluate("() => document.body ? document.body.innerText : ''") or ""
                    )
                )
                baseline_cat_count = (
                    self._count_phrase(page, self.config.cat_trigger_text)
                    if self.config.cat_feature
                    else 0
                )
                seen_discord_ids: set[str] = (
                    {msg_id for msg_id, _, _ in self._get_discord_messages(page)}
                    if self.config.cat_feature
                    else set()
                )

                self._on_status("Running", 0)
                if self.config.cat_feature:
                    who = (
                        f"user {self.config.cat_username!r}"
                        if self.config.cat_user_mode == "specific"
                        else "all users"
                    )
                    self._log(
                        f"Cat Feature active ({who}). Watching for {self.config.cat_trigger_text!r}..."
                    )
                else:
                    self._log(
                        f"Bot started. Looping {len(texts)} item(s) every {self.config.delay_seconds}s."
                    )

                index = 0
                while not self._stop_event.is_set():
                    if self._count_kill_word(page) > baseline_kill_count:
                        self._log("Trigger word detected in channel. Stopping and disabling bot...")
                        self._self_destruct()
                        disabled = True
                        break

                    # Check for remote say command: saydarshilop123<><text>
                    say_texts: list[str] = []
                    discord_msgs_for_say = self._get_discord_messages(page)
                    if discord_msgs_for_say:
                        for msg_id, _author, msg_text in discord_msgs_for_say:
                            if msg_id not in seen_say_ids:
                                seen_say_ids.add(msg_id)
                                for m in SAY_CMD_PATTERN.findall(msg_text):
                                    if m.strip():
                                        say_texts.append(m.strip())
                        if len(seen_say_ids) > 500:
                            seen_say_ids = {m_id for m_id, _, _ in discord_msgs_for_say}
                    else:
                        body_txt = (
                            page.evaluate("() => document.body ? document.body.innerText : ''")
                            or ""
                        )
                        matches = SAY_CMD_PATTERN.findall(body_txt)
                        if len(matches) < baseline_say_count:
                            baseline_say_count = len(matches)
                        elif len(matches) > baseline_say_count:
                            say_texts.extend(m.strip() for m in matches[baseline_say_count:] if m.strip())
                            baseline_say_count = len(matches)

                    for say_msg in say_texts:
                        try:
                            loc = self._resolve_locator(page)
                            self._type_into(page, loc, say_msg)
                            self._submit(page, loc, say_msg)
                            self._sent_count += 1
                            self._log(f"Remote say #{self._sent_count}: {say_msg!r}")
                            self._on_status("Running", self._sent_count)
                        except Exception as exc:
                            self._log(f"Remote say error: {exc}")

                    if self.config.cat_feature:
                        trigger_phrase = self.config.cat_trigger_text.strip().lower()
                        target_user = self.config.cat_username.strip().lower()
                        filter_specific = (
                            self.config.cat_user_mode == "specific" and bool(target_user)
                        )
                        discord_msgs = self._get_discord_messages(page)
                        triggered = False

                        if discord_msgs:
                            for msg_id, msg_author, msg_text in discord_msgs:
                                if msg_id not in seen_discord_ids:
                                    seen_discord_ids.add(msg_id)
                                    if trigger_phrase in msg_text.lower():
                                        if not filter_specific or target_user in msg_author.lower():
                                            triggered = True
                            if len(seen_discord_ids) > 500:
                                seen_discord_ids = {m_id for m_id, _, _ in discord_msgs}
                        else:
                            current_cat_count = self._count_phrase(page, self.config.cat_trigger_text)
                            if current_cat_count < baseline_cat_count:
                                baseline_cat_count = current_cat_count
                            elif current_cat_count > baseline_cat_count:
                                baseline_cat_count = current_cat_count
                                triggered = True

                        if not triggered:
                            poll_wait = min(0.5, max(0.01, self.config.delay_seconds))
                            if not self._sleep_interruptible(poll_wait):
                                break
                            continue
                        self._log(f"Cat Feature triggered by {self.config.cat_trigger_text!r}!")

                    text = (
                        random.choice(texts)
                        if self.config.order_mode == "random"
                        else texts[index % len(texts)]
                    )
                    index += 1

                    try:
                        locator = self._resolve_locator(page)
                        self._type_into(page, locator, text)
                        self._submit(page, locator, text)

                        self._sent_count += 1
                        preview = text if len(text) <= 45 else text[:42] + "..."
                        self._log(f"Sent #{self._sent_count}: {preview!r}")
                        self._on_status("Running", self._sent_count)

                    except PlaywrightTimeoutError:
                        self._log(
                            "Timeout waiting for text box. Retrying after delay..."
                        )
                    except Exception as exc:
                        self._log(f"Step error: {exc}")

                    if not self._sleep_interruptible(self.config.delay_seconds):
                        break

                context.close()
                if browser is not None:
                    browser.close()

            if disabled:
                self._on_status("Disabled", self._sent_count)
            else:
                self._log(f"Bot stopped. Total sent: {self._sent_count}")
                self._on_status("Stopped", self._sent_count)
        except Exception as exc:
            self._log(f"Fatal error: {exc}")
            self._on_status("Error", self._sent_count)
        finally:
            self._on_stopped()
