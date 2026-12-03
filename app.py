"""Tkinter GUI for the background Web Auto-Typer Bot."""

from __future__ import annotations

import json
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

from bot_engine import AutoTyperBot, BotConfig, DISCORD_SELECTOR

if getattr(sys, "frozen", False):
    APP_DIR = Path(sys.executable).resolve().parent
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR))
else:
    APP_DIR = Path(__file__).resolve().parent
    BUNDLE_DIR = APP_DIR

CONFIG_FILE = APP_DIR / "config.json"
DEMO_PAGE = BUNDLE_DIR / "demo_page.html"

DEFAULT_TEXTS = (
    "Hello from the background bot!\n"
    "Second message in the loop\n"
    "Third message — keeps repeating forever"
)


class AutoTyperApp:
    """Main desktop interface for configuring and running the auto-typer bot."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Web Auto-Typer Bot (Background)")
        self.root.geometry("780x760")
        self.root.minsize(680, 650)

        self.bot: AutoTyperBot | None = None

        self._build_variables()
        self._build_ui()
        self._load_config()
        self._toggle_submit_selector()
        self._toggle_cat_trigger()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_variables(self) -> None:
        self.url_var = tk.StringVar(value=DEMO_PAGE.as_uri())
        self.input_selector_var = tk.StringVar(value="#message-input")
        self.submit_mode_var = tk.StringVar(value="enter")
        self.submit_selector_var = tk.StringVar(value="#send-btn")
        self.delay_var = tk.StringVar(value="2")
        self.order_var = tk.StringVar(value="sequential")
        self.headless_var = tk.BooleanVar(value=True)
        self.persistent_var = tk.BooleanVar(value=True)
        self.self_identify_var = tk.BooleanVar(value=True)
        self.discord_mode_var = tk.BooleanVar(value=False)
        self.cat_feature_var = tk.BooleanVar(value=False)
        self.cat_trigger_var = tk.StringVar(value="has appeared!")
        self.cat_user_mode_var = tk.StringVar(value="specific")
        self.cat_username_var = tk.StringVar(value="Cat Bot")
        self.status_var = tk.StringVar(value="Idle  |  Sent: 0")

    def _build_ui(self) -> None:
        style = ttk.Style()
        if "vista" in style.theme_names():
            style.theme_use("vista")
        elif "clam" in style.theme_names():
            style.theme_use("clam")

        container = ttk.Frame(self.root, padding=14)
        container.pack(fill=tk.BOTH, expand=True)
        container.columnconfigure(0, weight=1)
        container.rowconfigure(2, weight=2)
        container.rowconfigure(4, weight=1)

        # --- 1. Target Web Page ---
        target_frame = ttk.LabelFrame(container, text="Target Web Page", padding=10)
        target_frame.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        target_frame.columnconfigure(1, weight=1)

        ttk.Label(target_frame, text="Page URL:").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=4)
        ttk.Entry(target_frame, textvariable=self.url_var).grid(row=0, column=1, sticky="ew", pady=4)
        ttk.Button(target_frame, text="Use Demo Page", command=self._use_demo_page).grid(
            row=0, column=2, padx=(8, 0), pady=4
        )

        ttk.Label(target_frame, text="Input CSS Selector:").grid(
            row=1, column=0, sticky="w", padx=(0, 8), pady=4
        )
        ttk.Combobox(
            target_frame,
            textvariable=self.input_selector_var,
            values=[
                "#message-input",
                DISCORD_SELECTOR,
                'div[role="textbox"]',
                "textarea",
                'input[type="text"]',
            ],
        ).grid(row=1, column=1, columnspan=2, sticky="ew", pady=4)

        ttk.Label(target_frame, text="Submit Action:").grid(
            row=2, column=0, sticky="w", padx=(0, 8), pady=4
        )
        submit_row = ttk.Frame(target_frame)
        submit_row.grid(row=2, column=1, columnspan=2, sticky="ew", pady=4)
        submit_row.columnconfigure(3, weight=1)

        for col, (label, val) in enumerate(
            [("Press Enter", "enter"), ("Click Button", "click"), ("Type Only", "none")]
        ):
            ttk.Radiobutton(
                submit_row,
                text=label,
                value=val,
                variable=self.submit_mode_var,
                command=self._toggle_submit_selector,
            ).grid(row=0, column=col, padx=(0, 12))

        self.submit_selector_entry = ttk.Entry(submit_row, textvariable=self.submit_selector_var)
        self.submit_selector_entry.grid(row=0, column=3, sticky="ew")

        smart_row = ttk.Frame(target_frame)
        smart_row.grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Checkbutton(
            smart_row,
            text="Self-Identification (Auto-detect text box on page)",
            variable=self.self_identify_var,
        ).pack(side=tk.LEFT, padx=(0, 18))
        ttk.Checkbutton(
            smart_row,
            text="Discord Mode (Slate editor + Enter submit)",
            variable=self.discord_mode_var,
            command=self._on_discord_toggle,
        ).pack(side=tk.LEFT)

        cat_row = ttk.Frame(target_frame)
        cat_row.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        cat_row.columnconfigure(2, weight=1)
        ttk.Checkbutton(
            cat_row,
            text="Cat Feature (Only send when text appears):",
            variable=self.cat_feature_var,
            command=self._toggle_cat_trigger,
        ).grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.cat_trigger_entry = ttk.Entry(cat_row, textvariable=self.cat_trigger_var)
        self.cat_trigger_entry.grid(row=0, column=1, columnspan=2, sticky="ew")

        user_row = ttk.Frame(target_frame)
        user_row.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        user_row.columnconfigure(3, weight=1)
        ttk.Label(user_row, text="Respond to:").grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.all_users_radio = ttk.Radiobutton(
            user_row,
            text="All Users",
            value="all",
            variable=self.cat_user_mode_var,
            command=self._toggle_cat_trigger,
        )
        self.all_users_radio.grid(row=0, column=1, padx=(0, 12))
        self.specific_user_radio = ttk.Radiobutton(
            user_row,
            text="Specific User Only:",
            value="specific",
            variable=self.cat_user_mode_var,
            command=self._toggle_cat_trigger,
        )
        self.specific_user_radio.grid(row=0, column=2, padx=(0, 8))
        self.cat_username_entry = ttk.Entry(user_row, textvariable=self.cat_username_var)
        self.cat_username_entry.grid(row=0, column=3, sticky="ew")

        # --- 2. Timing & Background Mode ---
        timing_frame = ttk.LabelFrame(container, text="Delay & Background Settings", padding=10)
        timing_frame.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        timing_frame.columnconfigure(7, weight=1)

        ttk.Label(timing_frame, text="Delay (seconds):").grid(row=0, column=0, sticky="w", padx=(0, 8))
        ttk.Entry(timing_frame, textvariable=self.delay_var, width=8).grid(row=0, column=1, sticky="w")

        for idx, sec in enumerate(["0", "1", "2", "5", "10", "30"], start=2):
            ttk.Button(
                timing_frame,
                text=f"{sec}s",
                width=4,
                command=lambda s=sec: self.delay_var.set(s),
            ).grid(row=0, column=idx, padx=(6, 0))

        ttk.Label(timing_frame, text="Order:").grid(row=0, column=8, sticky="e", padx=(12, 6))
        ttk.Combobox(
            timing_frame,
            textvariable=self.order_var,
            values=["sequential", "random"],
            state="readonly",
            width=11,
        ).grid(row=0, column=9, sticky="e")

        options_row = ttk.Frame(timing_frame)
        options_row.grid(row=1, column=0, columnspan=9, sticky="w", pady=(8, 0))
        ttk.Checkbutton(
            options_row,
            text="Run in background (Headless — no visible browser window)",
            variable=self.headless_var,
        ).pack(side=tk.LEFT, padx=(0, 18))
        ttk.Checkbutton(
            options_row,
            text="Save login session (Persistent profile)",
            variable=self.persistent_var,
        ).pack(side=tk.LEFT)

        # --- 3. Text List Input Field ---
        text_frame = ttk.LabelFrame(
            container, text="Text List Input Field (one entry per line — loops forever)", padding=10
        )
        text_frame.grid(row=2, column=0, sticky="nsew", pady=(0, 10))
        text_frame.columnconfigure(0, weight=1)
        text_frame.rowconfigure(0, weight=1)

        self.texts_box = scrolledtext.ScrolledText(text_frame, height=8, font=("Consolas", 10), wrap=tk.WORD)
        self.texts_box.grid(row=0, column=0, sticky="nsew")

        text_btns = ttk.Frame(text_frame)
        text_btns.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        ttk.Button(text_btns, text="Load from .txt file", command=self._load_txt_file).pack(
            side=tk.LEFT, padx=(0, 8)
        )
        ttk.Button(text_btns, text="Clear List", command=lambda: self.texts_box.delete("1.0", tk.END)).pack(
            side=tk.LEFT
        )

        # --- 4. Controls & Status ---
        ctrl_frame = ttk.Frame(container)
        ctrl_frame.grid(row=3, column=0, sticky="ew", pady=(0, 10))

        self.start_btn = ttk.Button(ctrl_frame, text="Start Bot", command=self._start_bot)
        self.start_btn.pack(side=tk.LEFT, padx=(0, 8))

        self.stop_btn = ttk.Button(ctrl_frame, text="Stop Bot", command=self._stop_bot, state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, padx=(0, 16))

        ttk.Label(ctrl_frame, textvariable=self.status_var, font=("Segoe UI", 10, "bold")).pack(
            side=tk.LEFT
        )

        # --- 5. Live Log ---
        log_frame = ttk.LabelFrame(container, text="Activity Log", padding=8)
        log_frame.grid(row=4, column=0, sticky="nsew")
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)

        self.log_box = scrolledtext.ScrolledText(
            log_frame, height=7, font=("Consolas", 9), state=tk.DISABLED, wrap=tk.WORD
        )
        self.log_box.grid(row=0, column=0, sticky="nsew")

    def _on_discord_toggle(self) -> None:
        if self.discord_mode_var.get():
            self.input_selector_var.set(DISCORD_SELECTOR)
            self.submit_mode_var.set("enter")
            self._toggle_submit_selector()

    def _toggle_submit_selector(self) -> None:
        state = tk.NORMAL if self.submit_mode_var.get() == "click" else tk.DISABLED
        self.submit_selector_entry.configure(state=state)

    def _toggle_cat_trigger(self) -> None:
        cat_on = self.cat_feature_var.get()
        state = tk.NORMAL if cat_on else tk.DISABLED
        self.cat_trigger_entry.configure(state=state)
        self.all_users_radio.configure(state=state)
        self.specific_user_radio.configure(state=state)
        user_state = (
            tk.NORMAL if (cat_on and self.cat_user_mode_var.get() == "specific") else tk.DISABLED
        )
        self.cat_username_entry.configure(state=user_state)

    def _use_demo_page(self) -> None:
        self.discord_mode_var.set(False)
        self.url_var.set(DEMO_PAGE.as_uri())
        self.input_selector_var.set("#message-input")
        self.submit_mode_var.set("enter")
        self.submit_selector_var.set("#send-btn")
        self._toggle_submit_selector()

    def _load_txt_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Select a text file",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        )
        if not path:
            return
        content = Path(path).read_text(encoding="utf-8")
        self.texts_box.delete("1.0", tk.END)
        self.texts_box.insert("1.0", content)

    def _append_log(self, msg: str) -> None:
        def _update() -> None:
            self.log_box.configure(state=tk.NORMAL)
            self.log_box.insert(tk.END, msg + "\n")
            self.log_box.see(tk.END)
            self.log_box.configure(state=tk.DISABLED)

        self.root.after(0, _update)

    def _update_status(self, status: str, count: int) -> None:
        self.root.after(0, lambda: self.status_var.set(f"{status}  |  Sent: {count}"))

    def _on_bot_stopped(self) -> None:
        def _reset() -> None:
            self.start_btn.configure(state=tk.NORMAL)
            self.stop_btn.configure(state=tk.DISABLED)

        self.root.after(0, _reset)

    def _start_bot(self) -> None:
        url = self.url_var.get().strip()
        selector = self.input_selector_var.get().strip()
        raw_texts = self.texts_box.get("1.0", tk.END).splitlines()
        texts = [line.strip() for line in raw_texts if line.strip()]

        if not url:
            messagebox.showerror("Missing URL", "Please enter a Target URL.")
            return
        if not selector and not self.self_identify_var.get() and not self.discord_mode_var.get():
            messagebox.showerror("Missing Selector", "Please enter an Input CSS Selector.")
            return
        if not texts:
            messagebox.showerror("Empty Text List", "Please enter at least one line of text.")
            return

        try:
            delay = float(self.delay_var.get().strip())
            if delay < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid Delay", "Delay must be a number >= 0 seconds.")
            return

        self._save_config()

        config = BotConfig(
            url=url,
            input_selector=selector or "input[type='text']",
            texts=texts,
            delay_seconds=delay,
            submit_mode=self.submit_mode_var.get(),
            submit_selector=self.submit_selector_var.get().strip(),
            order_mode=self.order_var.get(),
            headless=self.headless_var.get(),
            persistent_profile=self.persistent_var.get(),
            profile_dir=str(APP_DIR / "browser_profile"),
            self_identify=self.self_identify_var.get(),
            discord_mode=self.discord_mode_var.get(),
            cat_feature=self.cat_feature_var.get(),
            cat_trigger_text=self.cat_trigger_var.get().strip() or "has appeared!",
            cat_user_mode=self.cat_user_mode_var.get(),
            cat_username=self.cat_username_var.get().strip() or "Cat Bot",
        )

        self.start_btn.configure(state=tk.DISABLED)
        self.stop_btn.configure(state=tk.NORMAL)

        self.bot = AutoTyperBot(
            config=config,
            on_log=self._append_log,
            on_status=self._update_status,
            on_stopped=self._on_bot_stopped,
        )
        self.bot.start()

    def _stop_bot(self) -> None:
        if self.bot and self.bot.is_running:
            self.stop_btn.configure(state=tk.DISABLED)
            self.bot.stop()

    def _save_config(self) -> None:
        data = {
            "url": self.url_var.get(),
            "input_selector": self.input_selector_var.get(),
            "submit_mode": self.submit_mode_var.get(),
            "submit_selector": self.submit_selector_var.get(),
            "delay": self.delay_var.get(),
            "order": self.order_var.get(),
            "headless": self.headless_var.get(),
            "persistent": self.persistent_var.get(),
            "self_identify": self.self_identify_var.get(),
            "discord_mode": self.discord_mode_var.get(),
            "cat_feature": self.cat_feature_var.get(),
            "cat_trigger": self.cat_trigger_var.get(),
            "cat_user_mode": self.cat_user_mode_var.get(),
            "cat_username": self.cat_username_var.get(),
            "texts": self.texts_box.get("1.0", tk.END).rstrip("\n"),
        }
        CONFIG_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def _load_config(self) -> None:
        if not CONFIG_FILE.exists():
            self.texts_box.insert("1.0", DEFAULT_TEXTS)
            return
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            self.url_var.set(data.get("url", DEMO_PAGE.as_uri()))
            self.input_selector_var.set(data.get("input_selector", "#message-input"))
            self.submit_mode_var.set(data.get("submit_mode", "enter"))
            self.submit_selector_var.set(data.get("submit_selector", "#send-btn"))
            self.delay_var.set(str(data.get("delay", "2")))
            self.order_var.set(data.get("order", "sequential"))
            self.headless_var.set(bool(data.get("headless", True)))
            self.persistent_var.set(bool(data.get("persistent", True)))
            self.self_identify_var.set(bool(data.get("self_identify", True)))
            self.discord_mode_var.set(bool(data.get("discord_mode", False)))
            self.cat_feature_var.set(bool(data.get("cat_feature", False)))
            self.cat_trigger_var.set(data.get("cat_trigger", "has appeared!"))
            self.cat_user_mode_var.set(data.get("cat_user_mode", "specific"))
            self.cat_username_var.set(data.get("cat_username", "Cat Bot"))
            self.texts_box.insert("1.0", data.get("texts", DEFAULT_TEXTS))
        except Exception:
            self.texts_box.insert("1.0", DEFAULT_TEXTS)

    def _on_close(self) -> None:
        if self.bot and self.bot.is_running:
            self.bot.stop()
        self._save_config()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    AutoTyperApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
