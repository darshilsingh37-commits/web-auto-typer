"""Background browser automation engine using Playwright."""

from __future__ import annotations

import random
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from playwright.sync_api import BrowserContext, Page, TimeoutError as PlaywrightTimeoutError, sync_playwright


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

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        """Start the bot loop in a daemon background thread."""
        if self.is_running:
            return
        self._stop_event.clear()
        self._sent_count = 0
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
        """Sleep in short increments so Stop responds immediately. Returns False if stopped."""
        return not self._stop_event.wait(timeout=max(0.0, seconds))

    def _submit(self, page: Page, locator) -> None:
        if self.config.submit_mode == "enter":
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

    def _run(self) -> None:
        texts = [t for t in self.config.texts if t.strip()]
        if not texts:
            self._log("Error: Text list is empty.")
            self._on_status("Error", 0)
            self._on_stopped()
            return

        browser = None
        context = None
        try:
            self._on_status("Starting browser...", 0)
            mode_label = "headless (background)" if self.config.headless else "visible"
            self._log(f"Launching Chromium in {mode_label} mode...")

            with sync_playwright() as pw:
                context, browser = self._open_context(pw)
                page = context.pages[0] if context.pages else context.new_page()

                self._log(f"Navigating to {self.config.url}")
                page.goto(self.config.url, wait_until="domcontentloaded", timeout=30000)

                self._on_status("Running", 0)
                self._log(
                    f"Bot started. Looping {len(texts)} item(s) every {self.config.delay_seconds}s."
                )

                index = 0
                while not self._stop_event.is_set():
                    text = (
                        random.choice(texts)
                        if self.config.order_mode == "random"
                        else texts[index % len(texts)]
                    )
                    index += 1

                    try:
                        locator = page.locator(self.config.input_selector).first
                        locator.wait_for(state="visible", timeout=15000)

                        is_contenteditable = locator.evaluate(
                            "el => el.isContentEditable || el.getAttribute('role') === 'textbox'"
                        )
                        if is_contenteditable:
                            locator.click()
                            if self.config.clear_before_type:
                                page.keyboard.press("Control+A")
                                page.keyboard.press("Backspace")
                            locator.press_sequentially(text, delay=15)
                        elif self.config.clear_before_type:
                            locator.fill(text)
                        else:
                            locator.click()
                            locator.press_sequentially(text, delay=15)

                        self._submit(page, locator)

                        self._sent_count += 1
                        preview = text if len(text) <= 45 else text[:42] + "..."
                        self._log(f"Sent #{self._sent_count}: {preview!r}")
                        self._on_status("Running", self._sent_count)

                    except PlaywrightTimeoutError:
                        self._log(
                            f"Timeout waiting for selector '{self.config.input_selector}'. Retrying after delay..."
                        )
                    except Exception as exc:
                        self._log(f"Step error: {exc}")

                    if not self._sleep_interruptible(self.config.delay_seconds):
                        break

                context.close()
                if browser is not None:
                    browser.close()

            self._log(f"Bot stopped. Total sent: {self._sent_count}")
            self._on_status("Stopped", self._sent_count)
        except Exception as exc:
            self._log(f"Fatal error: {exc}")
            self._on_status("Error", self._sent_count)
        finally:
            self._on_stopped()
