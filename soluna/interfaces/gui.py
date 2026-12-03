"""Modern dark desktop GUI for Project Soluna using Python's built-in tkinter."""

from __future__ import annotations

import ctypes
import json
import shutil
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, simpledialog, ttk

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


# Modern Obsidian & Soft-Violet Palette
BG_APP = "#0d0f14"
BG_HEADER = "#11141c"
BG_CARD = "#151822"
BG_INPUT_DOCK = "#181c28"
BG_CONTROL = "#202536"
BG_CONTROL_HOVER = "#2a3046"
BORDER_SUBTLE = "#232838"
BORDER_FOCUS = "#7c6af7"

FG_PRIMARY = "#edf0f7"
FG_SECONDARY = "#98a2b8"
FG_MUTED = "#667085"

ACCENT = "#7c6af7"
ACCENT_HOVER = "#9182ff"
ACCENT_USER = "#4fd1c5"
STATUS_READY = "#34d399"
STATUS_THINK = "#a78bfa"
STATUS_IMAGE = "#fbbf24"


def _apply_windows_dark_titlebar(root: tk.Tk) -> None:
    """Enable native Windows 10/11 dark title bar (no ugly white chrome)."""
    if sys.platform != "win32":
        return
    try:
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        value = ctypes.c_int(1)
        # DWMWA_USE_IMMERSIVE_DARK_MODE (20 on Win11/modern Win10, 19 on older Win10)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:  # noqa: BLE001
        pass


class GenesisGUI:
    """Sleek local desktop window on top of CognitionCore."""

    def __init__(self, core: CognitionCore, config: SolunaConfig) -> None:
        self.core = core
        self.config = config
        self._busy = False
        self._attached_image: Path | None = None
        self._tk_images: list[tk.PhotoImage] = []
        self._pulse_step = 0
        self._pulse_mode = "ready"  # "ready" | "thinking" | "image"
        self._stream_header_written = False

        self.root = tk.Tk()
        self.root.title(f"Soluna — {core.identity.display_name}")
        self.root.geometry("980x720")
        self.root.minsize(720, 520)
        self.root.configure(bg=BG_APP)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self._configure_styles()
        self._build_layout()
        _apply_windows_dark_titlebar(self.root)

        self._append_system(
            f"Soluna v{__version__}  ·  {core.adapter.model_name}  ·  "
            f"Last spoke: {core.elapsed_since_last_session()}"
        )
        self._animate_status_pulse()

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Soluna.Vertical.TScrollbar",
            gripcount=0,
            background=BG_CONTROL,
            darkcolor=BG_APP,
            lightcolor=BG_APP,
            troughcolor=BG_APP,
            bordercolor=BG_APP,
            arrowcolor=BG_APP,
            relief="flat",
            width=8,
        )
        style.map(
            "Soluna.Vertical.TScrollbar",
            background=[("active", BORDER_FOCUS), ("hover", BG_CONTROL_HOVER)],
        )

    def _bind_hover(self, widget: tk.Widget, normal_bg: str, hover_bg: str) -> None:
        widget.bind("<Enter>", lambda _e: widget.configure(bg=hover_bg))
        widget.bind("<Leave>", lambda _e: widget.configure(bg=normal_bg))

    def _build_layout(self) -> None:
        # ── Top Header ────────────────────────────────────────────────────────
        header_wrap = tk.Frame(self.root, bg=BORDER_SUBTLE, pady=0)
        header_wrap.pack(fill=tk.X)

        header = tk.Frame(header_wrap, bg=BG_HEADER, padx=20, pady=12)
        header.pack(fill=tk.X, pady=(0, 1))

        # Left: Breathing status dot + Entity Title
        left_hdr = tk.Frame(header, bg=BG_HEADER)
        left_hdr.pack(side=tk.LEFT)

        self.status_dot = tk.Canvas(
            left_hdr, width=12, height=12, bg=BG_HEADER, highlightthickness=0
        )
        self.status_dot.pack(side=tk.LEFT, padx=(0, 10), pady=2)
        self._dot_id = self.status_dot.create_oval(2, 2, 10, 10, fill=STATUS_READY, outline="")

        self.title_label = tk.Label(
            left_hdr,
            text=self.core.identity.display_name,
            bg=BG_HEADER,
            fg=FG_PRIMARY,
            font=("Segoe UI Semibold", 13),
        )
        self.title_label.pack(side=tk.LEFT)

        # Right: Subtle Advanced menu + Status pill
        self.advanced_btn = tk.Menubutton(
            header,
            text="Advanced ▾",
            bg=BG_HEADER,
            fg=FG_MUTED,
            activebackground=BG_CONTROL,
            activeforeground=FG_PRIMARY,
            relief=tk.FLAT,
            font=("Segoe UI", 9),
            padx=10,
            pady=4,
            cursor="hand2",
        )
        self.advanced_menu = tk.Menu(
            self.advanced_btn,
            tearoff=0,
            bg=BG_CARD,
            fg=FG_PRIMARY,
            activebackground=ACCENT,
            activeforeground="#ffffff",
            relief=tk.FLAT,
            font=("Segoe UI", 10),
        )
        self.advanced_menu.add_command(label="Clear All Memory...", command=self._clear_all_memory)
        self.advanced_btn.configure(menu=self.advanced_menu)
        self.advanced_btn.pack(side=tk.RIGHT, padx=(8, 0))
        self._bind_hover(self.advanced_btn, BG_HEADER, BG_CONTROL)

        self.status_label = tk.Label(
            header,
            text=f"{self.core.adapter.model_name}",
            bg=BG_CARD,
            fg=FG_SECONDARY,
            font=("Segoe UI", 9),
            padx=10,
            pady=3,
        )
        self.status_label.pack(side=tk.RIGHT)

        # ── Bottom Floating Input Dock (packed BEFORE chat_container so it never gets clipped) ──
        dock_outer = tk.Frame(self.root, bg=BG_APP, padx=24, pady=14)
        dock_outer.pack(side=tk.BOTTOM, fill=tk.X)

        # Attachment pill (hidden until a photo is attached)
        self.attach_bar = tk.Frame(dock_outer, bg=BG_APP)
        self.attach_label = tk.Label(
            self.attach_bar,
            text="",
            bg=BG_CONTROL,
            fg=ACCENT_USER,
            font=("Segoe UI", 9),
            padx=10,
            pady=3,
        )
        self.attach_label.pack(side=tk.LEFT)
        self.attach_clear_btn = tk.Button(
            self.attach_bar,
            text="×",
            command=self._clear_attachment,
            bg=BG_CONTROL,
            fg=FG_SECONDARY,
            activebackground=BG_CONTROL_HOVER,
            activeforeground=FG_PRIMARY,
            relief=tk.FLAT,
            font=("Segoe UI", 9, "bold"),
            padx=6,
            pady=2,
            cursor="hand2",
        )
        self.attach_clear_btn.pack(side=tk.LEFT, padx=(2, 0))

        # Focus-ring border wrapper around the input dock
        self.dock_border = tk.Frame(dock_outer, bg=BORDER_SUBTLE, padx=1, pady=1)
        self.dock_border.pack(fill=tk.X)

        dock_inner = tk.Frame(self.dock_border, bg=BG_INPUT_DOCK, padx=10, pady=8)
        dock_inner.pack(fill=tk.X)

        self.attach_btn = tk.Button(
            dock_inner,
            text="+",
            command=self._pick_image,
            bg=BG_CONTROL,
            fg=FG_PRIMARY,
            activebackground=BG_CONTROL_HOVER,
            activeforeground="#ffffff",
            relief=tk.FLAT,
            font=("Segoe UI", 12, "bold"),
            padx=10,
            pady=2,
            cursor="hand2",
        )
        self.attach_btn.pack(side=tk.LEFT, padx=(0, 8))
        self._bind_hover(self.attach_btn, BG_CONTROL, BG_CONTROL_HOVER)

        self.mode_var = tk.StringVar(value="Instant")
        self.mode_menu = tk.OptionMenu(dock_inner, self.mode_var, "Instant", "Thinking", "Image")
        self.mode_menu.configure(
            bg=BG_CONTROL,
            fg=FG_SECONDARY,
            activebackground=BG_CONTROL_HOVER,
            activeforeground=FG_PRIMARY,
            highlightthickness=0,
            relief=tk.FLAT,
            font=("Segoe UI Semibold", 9),
            padx=10,
            pady=5,
            cursor="hand2",
        )
        self.mode_menu["menu"].configure(
            bg=BG_CARD,
            fg=FG_PRIMARY,
            activebackground=ACCENT,
            activeforeground="#ffffff",
            font=("Segoe UI", 10),
        )
        self.mode_menu.pack(side=tk.LEFT, padx=(0, 10))
        self._bind_hover(self.mode_menu, BG_CONTROL, BG_CONTROL_HOVER)

        self.entry = tk.Entry(
            dock_inner,
            bg=BG_INPUT_DOCK,
            fg=FG_PRIMARY,
            insertbackground=ACCENT_HOVER,
            selectbackground=ACCENT,
            selectforeground="#ffffff",
            font=("Segoe UI", 11),
            relief=tk.FLAT,
            borderwidth=0,
            highlightthickness=0,
        )
        self.entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=6, padx=(4, 10))
        self.entry.bind("<Return>", lambda _event: self._on_send())
        self.entry.bind("<FocusIn>", lambda _e: self.dock_border.configure(bg=BORDER_FOCUS))
        self.entry.bind("<FocusOut>", lambda _e: self.dock_border.configure(bg=BORDER_SUBTLE))
        self.entry.focus_set()

        self.send_btn = tk.Button(
            dock_inner,
            text="↑",
            command=self._on_send,
            bg=ACCENT,
            fg="#ffffff",
            activebackground=ACCENT_HOVER,
            activeforeground="#ffffff",
            relief=tk.FLAT,
            font=("Segoe UI", 12, "bold"),
            padx=14,
            pady=2,
            cursor="hand2",
        )
        self.send_btn.pack(side=tk.RIGHT)
        self._bind_hover(self.send_btn, ACCENT, ACCENT_HOVER)

        # ── Main Chat Canvas ──────────────────────────────────────────────────
        chat_container = tk.Frame(self.root, bg=BG_APP)
        chat_container.pack(fill=tk.BOTH, expand=True, padx=24, pady=(14, 4))

        self.chat_box = tk.Text(
            chat_container,
            wrap=tk.WORD,
            bg=BG_APP,
            fg=FG_PRIMARY,
            insertbackground=FG_PRIMARY,
            selectbackground=ACCENT,
            selectforeground="#ffffff",
            font=("Segoe UI", 11),
            relief=tk.FLAT,
            borderwidth=0,
            highlightthickness=0,
            padx=8,
            pady=8,
            spacing1=3,
            spacing2=3,
            spacing3=6,
            state=tk.DISABLED,
        )
        scrollbar = ttk.Scrollbar(
            chat_container,
            orient=tk.VERTICAL,
            command=self.chat_box.yview,
            style="Soluna.Vertical.TScrollbar",
        )
        self.chat_box.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y, padx=(6, 0))
        self.chat_box.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.chat_box.tag_config(
            "user_name",
            foreground=ACCENT_USER,
            font=("Segoe UI Semibold", 10),
            spacing1=10,
        )
        self.chat_box.tag_config(
            "user_body",
            foreground=FG_PRIMARY,
            font=("Segoe UI", 11),
            lmargin1=10,
            lmargin2=10,
            rmargin=10,
            background="#131924",
            spacing3=10,
        )
        self.chat_box.tag_config(
            "assistant_name",
            foreground=ACCENT_HOVER,
            font=("Segoe UI Semibold", 10),
            spacing1=10,
        )
        self.chat_box.tag_config(
            "assistant_body",
            foreground=FG_PRIMARY,
            font=("Segoe UI", 11),
            lmargin1=10,
            lmargin2=10,
            rmargin=10,
            spacing3=10,
        )
        self.chat_box.tag_config(
            "system",
            foreground=FG_MUTED,
            font=("Segoe UI", 9, "italic"),
            justify=tk.CENTER,
            spacing1=6,
            spacing3=8,
        )

    def _animate_status_pulse(self) -> None:
        """Smooth breathing dot animation in the header."""
        self._pulse_step = (self._pulse_step + 1) % 20
        palettes = {
            "ready": [STATUS_READY, "#2dd4bf", "#10b981", "#2dd4bf"],
            "thinking": [STATUS_THINK, "#c4b5fd", "#7c6af7", "#c4b5fd"],
            "image": [STATUS_IMAGE, "#fde68a", "#f59e0b", "#fde68a"],
        }
        colors = palettes.get(self._pulse_mode, palettes["ready"])
        color = colors[(self._pulse_step // 5) % len(colors)]
        try:
            self.status_dot.itemconfig(self._dot_id, fill=color)
            self.root.after(180, self._animate_status_pulse)
        except tk.TclError:
            pass

    def _append_text(self, prefix: str, body: str, role: str) -> None:
        self.chat_box.configure(state=tk.NORMAL)
        name_tag = "user_name" if role == "user" else "assistant_name"
        body_tag = "user_body" if role == "user" else "assistant_body"
        if prefix:
            self.chat_box.insert(tk.END, f"{prefix}\n", name_tag)
        self.chat_box.insert(tk.END, f"{body}\n\n", body_tag)
        self.chat_box.see(tk.END)
        self.chat_box.configure(state=tk.DISABLED)

    def _append_system(self, text: str) -> None:
        self.chat_box.configure(state=tk.NORMAL)
        self.chat_box.insert(tk.END, f"{text}\n", "system")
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
            self.attach_label.configure(text=f"Photo: {self._attached_image.name}")
            self.attach_bar.pack(fill=tk.X, pady=(0, 6), before=self.dock_border)
            self.mode_var.set("Image")

    def _clear_attachment(self) -> None:
        self._attached_image = None
        self.attach_bar.pack_forget()

    def _embed_image(self, image_path: Path) -> None:
        """Display a generated/edited PNG inline in the chat window."""
        try:
            img = tk.PhotoImage(file=str(image_path))
            max_w = 460
            if img.width() > max_w:
                factor = max(2, img.width() // max_w)
                img = img.subsample(factor, factor)
            self._tk_images.append(img)
            self.chat_box.configure(state=tk.NORMAL)
            self.chat_box.insert(tk.END, f"{self.core.identity.display_name}\n", "assistant_name")
            self.chat_box.image_create(tk.END, image=img)
            self.chat_box.insert(tk.END, f"\nSaved to {image_path}\n\n", "system")
            self.chat_box.see(tk.END)
            self.chat_box.configure(state=tk.DISABLED)
        except Exception:  # noqa: BLE001
            self._append_system(f"Image saved to {image_path}")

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
            self._pulse_mode = "image"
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
        self._pulse_mode = "thinking"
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
        self._pulse_mode = "ready"
        self._set_busy(False)
        if error_text:
            self._append_system(f"[Image Engine] {error_text}")
        elif image_path is not None:
            self._embed_image(image_path)

    def _append_stream_chunk(self, chunk: str) -> None:
        self.chat_box.configure(state=tk.NORMAL)
        if not self._stream_header_written:
            self.chat_box.insert(tk.END, f"{self.core.identity.display_name}\n", "assistant_name")
            self._stream_header_written = True
        self.chat_box.insert(tk.END, chunk, "assistant_body")
        self.chat_box.see(tk.END)
        self.chat_box.configure(state=tk.DISABLED)

    def _handle_stream_done(
        self,
        reply_text: str | None,
        generated_img: Path | None,
        img_error: str | None,
        error_text: str | None,
    ) -> None:
        self._pulse_mode = "ready"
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
            self.status_label.configure(text=status_note, fg=ACCENT_HOVER)
        else:
            self.status_label.configure(text=f"{self.core.adapter.model_name}", fg=FG_SECONDARY)
            self.entry.focus_set()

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
            shutil.rmtree(generated_dir, ignore_errors=True)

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
