"""Clickable desktop GUI for Project Soluna using Python's built-in tkinter."""

from __future__ import annotations

import json
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, simpledialog

from soluna import __stage__, __stage_label__, __version__
from soluna.cognition.core import CognitionCore
from soluna.config import SolunaConfig, load_config
from soluna.engine.base import EngineError
from soluna.engine.comfyui import ComfyUIClient, ensure_comfyui_running
from soluna.engine.factory import create_tiered_adapters
from soluna.engine.ollama import ensure_ollama_running
from soluna.identity.store import IdentityStore
from soluna.interfaces.cli import create_data_backup
from soluna.memory.episodic import EpisodicMemoryStore
from soluna.perception.shared_folder import SharedFolderObserver
from soluna.personality.store import PersonalityStore


BG_DARK = "#121318"
BG_PANEL = "#1b1d26"
BG_INPUT = "#242736"
FG_TEXT = "#e8eaf0"
FG_MUTED = "#9aa0b4"
ACCENT = "#7c6af7"
ACCENT_USER = "#5ec2b7"


class GenesisGUI:
    """Local desktop window on top of CognitionCore."""

    def __init__(self, core: CognitionCore, config: SolunaConfig) -> None:
        self.core = core
        self.config = config
        self._busy = False
        self._attached_image: Path | None = None
        self._tk_images: list[tk.PhotoImage] = []

        self.root = tk.Tk()
        self.root.title(f"Project Soluna v{__version__} — {core.identity.display_name}")
        self.root.geometry("980x680")
        self.root.minsize(760, 520)
        self.root.configure(bg=BG_DARK)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self._build_layout()
        self._append_system(
            f"Project Soluna v{__version__} (Stage {__stage__}: {__stage_label__})\n"
            f"Engine: {core.adapter.provider_name} / {core.adapter.model_name}  |  "
            f"Last spoke: {core.elapsed_since_last_session()}"
        )

    def _build_layout(self) -> None:
        # Top Header
        header = tk.Frame(self.root, bg=BG_PANEL, padx=14, pady=10)
        header.pack(fill=tk.X)

        self.title_label = tk.Label(
            header,
            text=self.core.identity.display_name,
            bg=BG_PANEL,
            fg=FG_TEXT,
            font=("Segoe UI", 14, "bold"),
        )
        self.title_label.pack(side=tk.LEFT)

        self.advanced_btn = tk.Menubutton(
            header,
            text="Advanced ▾",
            bg=BG_PANEL,
            fg=FG_MUTED,
            activebackground=BG_INPUT,
            activeforeground=FG_TEXT,
            relief=tk.FLAT,
            font=("Segoe UI", 9),
            padx=8,
            pady=2,
            cursor="hand2",
        )
        self.advanced_menu = tk.Menu(
            self.advanced_btn,
            tearoff=0,
            bg=BG_PANEL,
            fg=FG_TEXT,
            activebackground=ACCENT,
            activeforeground="#ffffff",
            relief=tk.FLAT,
            font=("Segoe UI", 10),
        )
        self.advanced_menu.add_command(label="Clear All Memory...", command=self._clear_all_memory)
        self.advanced_btn.configure(menu=self.advanced_menu)
        self.advanced_btn.pack(side=tk.RIGHT, padx=(10, 0))

        self.status_label = tk.Label(
            header,
            text=f"Stage {__stage__}  |  {self.core.adapter.provider_name}/{self.core.adapter.model_name}",
            bg=BG_PANEL,
            fg=FG_MUTED,
            font=("Segoe UI", 10),
        )
        self.status_label.pack(side=tk.RIGHT)

        # Main Body (Chat Interface)
        body = tk.Frame(self.root, bg=BG_DARK)
        body.pack(fill=tk.BOTH, expand=True, padx=12, pady=10)

        chat_frame = tk.Frame(body, bg=BG_DARK)
        chat_frame.pack(fill=tk.BOTH, expand=True)

        self.chat_box = scrolledtext.ScrolledText(
            chat_frame,
            wrap=tk.WORD,
            bg=BG_PANEL,
            fg=FG_TEXT,
            insertbackground=FG_TEXT,
            font=("Segoe UI", 11),
            relief=tk.FLAT,
            padx=12,
            pady=12,
            state=tk.DISABLED,
        )
        self.chat_box.pack(fill=tk.BOTH, expand=True)
        self.chat_box.tag_config("user", foreground=ACCENT_USER, font=("Segoe UI", 11, "bold"))
        self.chat_box.tag_config("assistant", foreground=ACCENT, font=("Segoe UI", 11, "bold"))
        self.chat_box.tag_config("system", foreground=FG_MUTED, font=("Segoe UI", 9, "italic"))

        # Attachment indicator row (hidden until an image is attached)
        self.attach_bar = tk.Frame(chat_frame, bg=BG_DARK)
        self.attach_label = tk.Label(
            self.attach_bar,
            text="",
            bg=BG_DARK,
            fg=ACCENT_USER,
            font=("Segoe UI", 9),
        )
        self.attach_label.pack(side=tk.LEFT)
        self.attach_clear_btn = tk.Button(
            self.attach_bar,
            text="×",
            command=self._clear_attachment,
            bg=BG_DARK,
            fg=FG_MUTED,
            activebackground=BG_DARK,
            activeforeground=FG_TEXT,
            relief=tk.FLAT,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
        )
        self.attach_clear_btn.pack(side=tk.LEFT, padx=(4, 0))

        # Input Row
        input_row = tk.Frame(chat_frame, bg=BG_DARK, pady=8)
        input_row.pack(fill=tk.X)

        self.attach_btn = tk.Button(
            input_row,
            text="+",
            command=self._pick_image,
            bg=BG_INPUT,
            fg=FG_TEXT,
            activebackground="#32364a",
            activeforeground="#ffffff",
            relief=tk.FLAT,
            font=("Segoe UI", 12, "bold"),
            padx=12,
            pady=4,
            cursor="hand2",
        )
        self.attach_btn.pack(side=tk.LEFT, padx=(0, 6))

        self.mode_var = tk.StringVar(value="Instant")
        self.mode_menu = tk.OptionMenu(input_row, self.mode_var, "Instant", "Thinking", "Image")
        self.mode_menu.configure(
            bg=BG_INPUT,
            fg=FG_TEXT,
            activebackground="#32364a",
            activeforeground="#ffffff",
            highlightthickness=0,
            relief=tk.FLAT,
            font=("Segoe UI", 9),
            padx=8,
            pady=6,
            cursor="hand2",
        )
        self.mode_menu["menu"].configure(
            bg=BG_PANEL,
            fg=FG_TEXT,
            activebackground=ACCENT,
            activeforeground="#ffffff",
            font=("Segoe UI", 10),
        )
        self.mode_menu.pack(side=tk.LEFT, padx=(0, 8))

        self.entry = tk.Entry(
            input_row,
            bg=BG_INPUT,
            fg=FG_TEXT,
            insertbackground=FG_TEXT,
            font=("Segoe UI", 11),
            relief=tk.FLAT,
        )
        self.entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=8, padx=(0, 8))
        self.entry.bind("<Return>", lambda _event: self._on_send())
        self.entry.focus_set()

        self.send_btn = tk.Button(
            input_row,
            text="Send",
            command=self._on_send,
            bg=ACCENT,
            fg="#ffffff",
            activebackground="#6756e8",
            activeforeground="#ffffff",
            relief=tk.FLAT,
            font=("Segoe UI", 10, "bold"),
            padx=18,
            pady=6,
            cursor="hand2",
        )
        self.send_btn.pack(side=tk.RIGHT)

    def _append_text(self, prefix: str, body: str, tag: str) -> None:
        self.chat_box.configure(state=tk.NORMAL)
        if prefix:
            self.chat_box.insert(tk.END, f"{prefix}\n", tag)
        self.chat_box.insert(tk.END, f"{body}\n\n")
        self.chat_box.see(tk.END)
        self.chat_box.configure(state=tk.DISABLED)

    def _append_system(self, text: str) -> None:
        self.chat_box.configure(state=tk.NORMAL)
        self.chat_box.insert(tk.END, f"{text}\n\n", "system")
        self.chat_box.see(tk.END)
        self.chat_box.configure(state=tk.DISABLED)

    def _pick_image(self) -> None:
        if self._busy:
            return
        selected = filedialog.askopenfilename(
            title="Attach an image to alter",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.webp"), ("All files", "*.*")],
            parent=self.root,
        )
        if selected:
            self._attached_image = Path(selected)
            self.attach_label.configure(text=f"Attached photo: {self._attached_image.name}")
            self.attach_bar.pack(fill=tk.X, before=self.entry.master)

    def _clear_attachment(self) -> None:
        self._attached_image = None
        self.attach_bar.pack_forget()

    def _embed_image(self, image_path: Path) -> None:
        """Display a generated/edited PNG inline in the chat window."""
        try:
            img = tk.PhotoImage(file=str(image_path))
            # Downscale large images so they fit comfortably in chat.
            max_w = 420
            if img.width() > max_w:
                factor = max(2, img.width() // max_w)
                img = img.subsample(factor, factor)
            self._tk_images.append(img)
            self.chat_box.configure(state=tk.NORMAL)
            self.chat_box.image_create(tk.END, image=img)
            self.chat_box.insert(tk.END, f"\n[Saved to {image_path}]\n\n", "system")
            self.chat_box.see(tk.END)
            self.chat_box.configure(state=tk.DISABLED)
        except Exception:  # noqa: BLE001
            self._append_system(f"[Image saved to {image_path}]")

    def _on_send(self) -> None:
        if self._busy:
            return
        text = self.entry.get().strip()
        if not text:
            return

        mode = self.mode_var.get()
        attached = self._attached_image
        self._clear_attachment()
        self.entry.delete(0, tk.END)
        user_display = f"{text}\n[Attached: {attached.name}]" if attached else text
        self._append_text("You", user_display, "user")

        if mode == "Image":
            self._set_busy(True, "Generating image...")

            def image_worker() -> None:
                try:
                    img_path = self.core.generate_or_edit_image(text, attached_image=attached)
                    self.root.after(0, self._handle_image_done, img_path, None)
                except Exception as exc:  # noqa: BLE001
                    self.root.after(0, self._handle_image_done, None, str(exc))

            threading.Thread(target=image_worker, daemon=True).start()
            return

        use_thinking = mode == "Thinking"
        self._set_busy(True, "Thinking deeply..." if use_thinking else "Replying...")
        self._stream_header_written = False

        def on_chunk(chunk: str) -> None:
            self.root.after(0, self._append_stream_chunk, chunk)

        def worker() -> None:
            try:
                response = self.core.respond_stream(
                    text,
                    on_chunk=on_chunk,
                    temperature=self.config.temperature,
                    force_thinker=use_thinking,
                    allow_auto_escalate=False,
                )
                self.root.after(0, self._handle_stream_done, response.text, None, None, None)
            except Exception as exc:  # noqa: BLE001
                self.root.after(0, self._handle_stream_done, None, None, None, str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _handle_image_done(self, image_path: Path | None, error_text: str | None) -> None:
        self._set_busy(False)
        if error_text:
            self._append_system(f"[Image Engine] {error_text}")
        elif image_path is not None:
            self._embed_image(image_path)

    def _append_stream_chunk(self, chunk: str) -> None:
        self.chat_box.configure(state=tk.NORMAL)
        if not self._stream_header_written:
            self.chat_box.insert(tk.END, f"{self.core.identity.display_name}\n", "assistant")
            self._stream_header_written = True
        self.chat_box.insert(tk.END, chunk)
        self.chat_box.see(tk.END)
        self.chat_box.configure(state=tk.DISABLED)

    def _handle_stream_done(
        self,
        reply_text: str | None,
        generated_img: Path | None,
        img_error: str | None,
        error_text: str | None,
    ) -> None:
        self._set_busy(False)
        if error_text:
            self._append_system(f"[Engine Error] {error_text}")
            return
        if self._stream_header_written:
            self.chat_box.configure(state=tk.NORMAL)
            self.chat_box.insert(tk.END, "\n\n")
            self.chat_box.see(tk.END)
            self.chat_box.configure(state=tk.DISABLED)
        elif reply_text is not None:
            self._append_text(self.core.identity.display_name, reply_text, "assistant")
        if generated_img is not None:
            self._embed_image(generated_img)
        if img_error:
            self._append_system(f"[Image Engine] {img_error}")

    def _set_busy(self, busy: bool, status_note: str | None = None) -> None:
        self._busy = busy
        state = tk.DISABLED if busy else tk.NORMAL
        self.send_btn.configure(state=state)
        self.entry.configure(state=state)
        if status_note:
            self.status_label.configure(text=status_note)
        else:
            self.status_label.configure(
                text=f"Stage {__stage__}  |  {self.core.adapter.provider_name}/{self.core.adapter.model_name}"
            )
            self.entry.focus_set()

    def _open_set_name(self) -> None:
        new_name = simpledialog.askstring(
            "Set Name",
            "Enter her permanent name (saved to data/identity.json):",
            parent=self.root,
        )
        if new_name and new_name.strip():
            updated = self.core.set_name(new_name.strip())
            self.title_label.configure(text=updated.display_name)
            self.root.title(f"Project Soluna v{__version__} — {updated.display_name}")
            self._append_system(f"Name permanently updated to: {updated.display_name}")

    def _open_personality(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("Personality (data/personality.json)")
        win.geometry("500x520")
        win.configure(bg=BG_DARK)

        personality = self.core.personality
        if not personality:
            tk.Label(win, text="Personality module not loaded.", bg=BG_DARK, fg=FG_TEXT).pack(pady=20)
            return

        tk.Label(
            win,
            text="Adjust Trait Weights (0.0 = low, 0.5 = balanced, 1.0 = high)",
            bg=BG_DARK,
            fg=FG_TEXT,
            font=("Segoe UI", 10, "bold"),
        ).pack(pady=(12, 6))

        sliders: dict[str, tk.DoubleVar] = {}
        for trait, value in sorted(personality.traits.items()):
            row = tk.Frame(win, bg=BG_DARK, padx=16, pady=3)
            row.pack(fill=tk.X)
            tk.Label(row, text=trait, width=18, anchor=tk.W, bg=BG_DARK, fg=FG_TEXT).pack(side=tk.LEFT)
            var = tk.DoubleVar(value=value)
            sliders[trait] = var
            tk.Scale(
                row,
                from_=0.0,
                to=1.0,
                resolution=0.05,
                orient=tk.HORIZONTAL,
                variable=var,
                bg=BG_DARK,
                fg=FG_TEXT,
                highlightthickness=0,
                troughcolor=BG_INPUT,
            ).pack(side=tk.RIGHT, fill=tk.X, expand=True)

        def save_traits() -> None:
            for t_name, var in sliders.items():
                if round(var.get(), 2) != round(self.core.personality.traits.get(t_name, 0.5), 2):
                    self.core.set_trait(t_name, var.get(), reason="GUI slider adjustment")
            self._append_system("Updated personality traits in data/personality.json.")
            win.destroy()

        tk.Button(
            win,
            text="Save Trait Weights",
            command=save_traits,
            bg=ACCENT,
            fg="#ffffff",
            relief=tk.FLAT,
            padx=14,
            pady=6,
        ).pack(pady=10)

        details = scrolledtext.ScrolledText(
            win, bg=BG_PANEL, fg=FG_TEXT, font=("Consolas", 9), height=10, relief=tk.FLAT
        )
        details.pack(fill=tk.BOTH, expand=True, padx=12, pady=(4, 12))
        details.insert(tk.END, json.dumps(personality.to_dict(), indent=2))
        details.configure(state=tk.DISABLED)

    def _open_facts(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("Long-Term Structured Memory (Facts)")
        win.geometry("620x460")
        win.configure(bg=BG_DARK)

        listbox = tk.Listbox(
            win, bg=BG_PANEL, fg=FG_TEXT, font=("Segoe UI", 10), selectbackground=ACCENT, relief=tk.FLAT
        )
        listbox.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)

        fact_ids: list[int] = []

        def refresh() -> None:
            listbox.delete(0, tk.END)
            fact_ids.clear()
            for fact in self.core.list_facts():
                fact_ids.append(fact.id)
                listbox.insert(tk.END, f"#{fact.id} [{fact.category}] {fact.content}")

        def add_manual_fact() -> None:
            text = simpledialog.askstring("Add Fact", "Enter a concrete fact to remember:", parent=win)
            if text and text.strip():
                self.core.add_fact("creator", text.strip())
                refresh()

        def delete_selected() -> None:
            sel = listbox.curselection()
            if not sel:
                return
            fid = fact_ids[sel[0]]
            self.core.delete_fact(fid)
            refresh()

        btn_row = tk.Frame(win, bg=BG_DARK)
        btn_row.pack(fill=tk.X, padx=12, pady=(0, 12))
        tk.Button(btn_row, text="Add Fact", command=add_manual_fact, bg=ACCENT, fg="#fff", relief=tk.FLAT, padx=12, pady=5).pack(side=tk.LEFT)
        tk.Button(btn_row, text="Delete Selected", command=delete_selected, bg="#b94a48", fg="#fff", relief=tk.FLAT, padx=12, pady=5).pack(side=tk.RIGHT)
        refresh()

    def _open_history(self) -> None:
        summaries = self.core.memory_store.get_recent_summaries(limit=20)
        lines = [
            f"[{s.session_started_at} | {s.session_id}]\n{s.summary}\n" for s in summaries
        ] or ["(No past session summaries saved yet.)"]
        self._show_text_window("Past Session Summaries", "\n".join(lines))

    def _open_prompt(self) -> None:
        self._show_text_window("Current System Prompt", self.core.current_system_prompt())

    def _show_text_window(self, title: str, content: str) -> None:
        win = tk.Toplevel(self.root)
        win.title(title)
        win.geometry("700x520")
        win.configure(bg=BG_DARK)
        box = scrolledtext.ScrolledText(win, wrap=tk.WORD, bg=BG_PANEL, fg=FG_TEXT, font=("Consolas", 10), relief=tk.FLAT, padx=10, pady=10)
        box.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        box.insert(tk.END, content)
        box.configure(state=tk.DISABLED)

    def _run_subconscious(self) -> None:
        if self._busy:
            return
        self._set_busy(True, "Running subconscious reflection...")

        def worker() -> None:
            try:
                result = self.core.reflect_on_session()
                msg = (
                    f"Subconscious reflection complete: "
                    f"{result.facts_added} fact(s), {result.interests_added} interest(s), "
                    f"{result.preferences_added} preference(s) learned."
                )
                self.root.after(0, self._finish_subconscious, msg)
            except Exception as exc:  # noqa: BLE001
                self.root.after(0, self._finish_subconscious, f"[Subconscious Error] {exc}")

        threading.Thread(target=worker, daemon=True).start()

    def _finish_subconscious(self, message: str) -> None:
        self._set_busy(False)
        self._append_system(message)

    def _do_backup(self) -> None:
        backup_path = create_data_backup(self.config.data_dir, self.config.backups_dir)
        messagebox.showinfo("Backup Created", f"Backup saved to:\n{backup_path}", parent=self.root)

    def _clear_all_memory(self) -> None:
        """Two-step guarded wipe of all conversations, facts, personality, and generated images."""
        if self._busy:
            return
        confirm_1 = messagebox.askyesno(
            "Warning: Erase All Memory",
            "This will PERMANENTLY erase all conversations, session summaries, long-term facts, "
            "perspectives, feedback, open questions, personality history, and generated images.\n\n"
            "This cannot be undone. Are you sure you want to continue?",
            icon="warning",
            parent=self.root,
        )
        if not confirm_1:
            return

        typed = simpledialog.askstring(
            "Final Confirmation",
            "Type CLEAR (in all caps) to permanently erase all memory:",
            parent=self.root,
        )
        if (typed or "").strip() != "CLEAR":
            messagebox.showinfo("Cancelled", "Memory wipe cancelled.", parent=self.root)
            return

        import shutil as _shutil

        self.core.close()
        for target in (
            self.config.memory_db_path,
            self.config.memory_db_path.with_suffix(".db-wal"),
            self.config.memory_db_path.with_suffix(".db-shm"),
            self.config.personality_path,
            self.config.identity_path,
        ):
            if target and target.exists():
                target.unlink(missing_ok=True)
        generated_dir = self.config.data_dir / "generated"
        if generated_dir.exists():
            _shutil.rmtree(generated_dir, ignore_errors=True)

        messagebox.showinfo(
            "Memory Cleared",
            "All memory and generated images have been erased. Soluna will now close—relaunch to start fresh.",
            parent=self.root,
        )
        self.root.destroy()

    def _on_close(self) -> None:
        if self._busy:
            return
        self._busy = True
        # Hide & close the window immediately so exit feels instant;
        # finish reflection + VRAM unload quietly in a background thread.
        self.root.withdraw()
        self.root.destroy()

        if self.core.session_turns():
            threading.Thread(target=self.core.reflect_and_close, daemon=False).start()
        else:
            threading.Thread(target=self.core.close, daemon=False).start()

    def run(self) -> int:
        self.root.mainloop()
        return 0


def run_gui(project_root: Path | None = None) -> int:
    """Initialize CognitionCore and launch the desktop GUI."""
    config = load_config(project_root)
    try:
        adapter, thinker_adapter, subconscious_adapter = create_tiered_adapters(config)
    except EngineError as exc:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Engine Configuration Error", str(exc))
        root.destroy()
        return 1

    comfy_client = ComfyUIClient(
        base_url=config.comfyui_base_url,
        checkpoint=config.comfyui_checkpoint,
    )
    core = CognitionCore(
        identity_store=IdentityStore(config.identity_path),
        memory_store=EpisodicMemoryStore(config.memory_db_path),
        adapter=adapter,
        thinker_adapter=thinker_adapter,
        subconscious_adapter=subconscious_adapter,
        personality_store=PersonalityStore(config.personality_path),
        shared_observer=SharedFolderObserver(config.data_dir / "shared"),
        image_client=comfy_client if comfy_client.is_reachable(timeout=0.4) else None,
        generated_dir=config.data_dir / "generated",
    )

    def _warmup_local_services() -> None:
        if config.provider == "ollama":
            ensure_ollama_running(config.ollama_base_url)
        if core.image_client is None and ensure_comfyui_running(config.comfyui_base_url):
            core.image_client = comfy_client

    threading.Thread(target=_warmup_local_services, daemon=True).start()
    app = GenesisGUI(core=core, config=config)
    return app.run()
