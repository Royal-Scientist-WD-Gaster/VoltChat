import tkinter as tk
from tkinter import ttk, messagebox, colorchooser, simpledialog
import requests
import threading
import time
import re
import random
import string
import json
import os
import sys
import subprocess

CLIENT_VERSION = "1.0.4"
HOST = "voltguy." + "pythonanywhere.com"
BASE_URL = f"https://{HOST}"
HEX_PATTERN = re.compile(r"^#[0-9a-fA-F]{6}$")
ROOM_PATTERN = re.compile(r"^[A-Z0-9]{8}$")
BASE36_CHARS = string.ascii_uppercase + string.digits
CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".voltchat_config.json")

def parse_version(v_str):
    try:
        return tuple(int(x) for x in str(v_str).lstrip("vV").split("."))
    except Exception:
        return (0, 0, 0)

def format_display_name(username):
    return f"{username} 🜲" if username == "Voltguy" else username

def resource_path(filename):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, filename)

def generate_room_code():
    return "".join(random.choices(BASE36_CHARS, k=8))

class ChatApp:
    def __init__(self, root):
        self.root = root
        self.root.withdraw()

        self.root.title(f"VoltChat Desktop v{CLIENT_VERSION}")
        self.root.geometry("760x540")
        self.root.minsize(580, 380)

        icon_file = resource_path("VltChtIco.png")
        if os.path.exists(icon_file):
            try:
                self._app_icon = tk.PhotoImage(file=icon_file)
                self.root.iconphoto(True, self._app_icon)
            except Exception:
                pass

        self._show_splash()

        cfg = self.load_local_config()
        self.username = cfg.get("username", "")
        self.pin = cfg.get("pin", "")
        default_col = f"#{random.randint(0x44, 0xFF):02X}{random.randint(0x44, 0xFF):02X}{random.randint(0x44, 0xFF):02X}"
        self.name_color = cfg.get("color", default_col)
        self.authenticated = False

        saved_rooms = [r for r in cfg.get("rooms", ["GLOBAL00"]) if ROOM_PATTERN.match(r)]
        if "GLOBAL00" not in saved_rooms:
            saved_rooms.insert(0, "GLOBAL00")
        self.rooms = saved_rooms
        self.active_room = cfg.get("active_room", "GLOBAL00")
        if self.active_room not in self.rooms:
            self.active_room = "GLOBAL00"

        self.room_histories = {r: [] for r in self.rooms}
        self.last_dm_id = 0
        self.online_users = []
        self.running = True
        self.session = requests.Session()

        self._build_ui()
        self.notebook.select(self.profile_tab)

        if self.username and len(self.pin) >= 4:
            self.save_profile(update_color=False, silent=True)

        threading.Thread(target=self.check_for_updates, args=(True,), daemon=True).start()
        threading.Thread(target=self.poll_server, daemon=True).start()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.root.after(1600, self._close_splash)

    def _show_splash(self):
        splash_bg = "#d8dce3"
        self.splash = tk.Toplevel(self.root)
        self.splash.overrideredirect(True)
        self.splash.configure(bg=splash_bg)
        self.splash.attributes("-topmost", True)

        w, h = 540, 580
        sw = self.splash.winfo_screenwidth()
        sh = self.splash.winfo_screenheight()
        x = (sw - w) // 2
        y = (sh - h) // 2
        self.splash.geometry(f"{w}x{h}+{x}+{y}")

        frame = tk.Frame(self.splash, bg=splash_bg, highlightbackground="#aeb4be", highlightthickness=1)
        frame.pack(fill="both", expand=True)

        logo_path = resource_path("ST_Logo.png")
        if not os.path.exists(logo_path):
            logo_path = "/home/wd-gaster/pictures/ST_Logo.png"

        self._splash_img = None
        if os.path.exists(logo_path):
            try:
                img = tk.PhotoImage(file=logo_path)
                scale = max(1, (img.width() + 511) // 512, (img.height() + 511) // 512)
                if scale > 1:
                    img = img.subsample(scale, scale)
                self._splash_img = img
            except Exception:
                pass

        center_box = tk.Frame(frame, bg=splash_bg)
        center_box.place(relx=0.5, rely=0.5, anchor="center")

        if self._splash_img:
            tk.Label(center_box, image=self._splash_img, bg=splash_bg).pack(pady=(0, 8))
        else:
            tk.Label(center_box, text="Sanchez Technologies", fg="#18191c", bg=splash_bg, font=("Sans", 20, "bold")).pack(pady=(0, 8))

        tk.Label(center_box, text="Loading VoltChat...", fg="#3a3f47", bg=splash_bg, font=("Sans", 11, "bold")).pack()
        self.splash.update()

    def _close_splash(self):
        if getattr(self, "splash", None):
            try:
                self.splash.destroy()
            except Exception:
                pass
            self.splash = None
        self.root.deiconify()

    def load_local_config(self):
        if os.path.exists(CONFIG_PATH):
            try:
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def save_local_config(self):
        data = {
            "username": self.username,
            "pin": self.pin,
            "color": self.name_color,
            "rooms": self.rooms,
            "active_room": self.active_room,
        }
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass
    def _build_ui(self):
        main_pane = tk.Frame(self.root, bg="#18191c")
        main_pane.pack(fill="both", expand=True)

        # ================= LEFT SIDEBAR =================
        self.sidebar = tk.Frame(main_pane, width=200, bg="#202225")
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        prof_card = tk.Frame(self.sidebar, bg="#292b2f", padx=10, pady=10)
        prof_card.pack(side="top", fill="x")

        self.sidebar_swatch = tk.Frame(prof_card, width=28, height=28, bg=self.name_color)
        self.sidebar_swatch.pack(side="left")

        prof_text_box = tk.Frame(prof_card, bg="#292b2f")
        prof_text_box.pack(side="left", padx=8, fill="x", expand=True)

        self.sidebar_user_lbl = tk.Label(
            prof_text_box, text="Not Logged In", fg="#ffffff", bg="#292b2f", font=("Sans", 10, "bold"), anchor="w"
        )
        self.sidebar_user_lbl.pack(fill="x")

        self.sidebar_sub_lbl = tk.Label(
            prof_text_box, text="Set Profile & PIN", fg="#b9bbbe", bg="#292b2f", font=("Sans", 8), anchor="w"
        )
        self.sidebar_sub_lbl.pack(fill="x")

        tk.Label(
            self.sidebar, text="CHAT ROOMS", fg="#8e9297", bg="#202225", font=("Sans", 8, "bold"), anchor="w"
        ).pack(fill="x", padx=10, pady=(12, 4))

        add_room_bar = tk.Frame(self.sidebar, bg="#202225")
        add_room_bar.pack(fill="x", padx=8, pady=(0, 6))

        self.new_room_var = tk.StringVar()
        room_entry = tk.Entry(
            add_room_bar, textvariable=self.new_room_var, width=10, bg="#2f3136", fg="#ffffff",
            insertbackground="#ffffff", relief="flat", font=("Monospace", 9)
        )
        room_entry.pack(side="left", fill="x", expand=True, ipady=3)
        room_entry.bind("<Return>", lambda e: self.add_room_from_entry())

        tk.Button(
            add_room_bar, text="+", command=self.add_room_from_entry, bg="#3ba55d", fg="#ffffff",
            relief="flat", font=("Sans", 9, "bold"), padx=6
        ).pack(side="left", padx=(4, 2))

        tk.Button(
            add_room_bar, text="Rnd", command=self.add_random_room, bg="#5865f2", fg="#ffffff",
            relief="flat", font=("Sans", 8, "bold"), padx=4
        ).pack(side="left")

        self.room_tabs_frame = tk.Frame(self.sidebar, bg="#202225")
        self.room_tabs_frame.pack(fill="x", padx=6)

        tk.Label(
            self.sidebar, text="ONLINE IN ROOM", fg="#8e9297", bg="#202225", font=("Sans", 8, "bold"), anchor="w"
        ).pack(fill="x", padx=10, pady=(14, 4))

        self.online_list_frame = tk.Frame(self.sidebar, bg="#202225")
        self.online_list_frame.pack(fill="both", expand=True, padx=6)

        # ================= RIGHT CONTENT AREA =================
        right_area = tk.Frame(main_pane)
        right_area.pack(side="right", fill="both", expand=True)

        self.notebook = ttk.Notebook(right_area)
        self.notebook.pack(fill="both", expand=True, padx=6, pady=6)

        self.chat_tab = ttk.Frame(self.notebook)
        self.dm_tab = ttk.Frame(self.notebook)
        self.profile_tab = ttk.Frame(self.notebook)

        self.notebook.add(self.chat_tab, text="  Room Chat  ")
        self.notebook.add(self.dm_tab, text="  Direct Messages  ")
        self.notebook.add(self.profile_tab, text="  Profile & PIN  ")

        # --- Room Chat Tab ---
        top_room_bar = ttk.Frame(self.chat_tab)
        top_room_bar.pack(side="top", fill="x", padx=6, pady=(6, 0))
        self.active_room_lbl = ttk.Label(
            top_room_bar, text=f"Room: {self.active_room}  (Right-click message to Report or Delete)", font=("Sans", 9, "bold")
        )
        self.active_room_lbl.pack(side="left")

        input_frame = ttk.Frame(self.chat_tab)
        input_frame.pack(side="bottom", fill="x", padx=6, pady=6)

        self.msg_entry = ttk.Entry(input_frame, font=("Sans", 10))
        self.msg_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.msg_entry.bind("<Return>", lambda e: self.send_message())

        ttk.Button(input_frame, text="Send", command=self.send_message).pack(side="right")

        chat_frame = ttk.Frame(self.chat_tab)
        chat_frame.pack(side="top", fill="both", expand=True, padx=6, pady=(4, 0))

        self.chat_display = tk.Text(
            chat_frame, wrap="word", state="disabled", bg="#1e1e1e", fg="#f0f0f0",
            font=("Sans", 10), padx=12, pady=10, relief="flat", cursor="arrow"
        )
        scrollbar = ttk.Scrollbar(chat_frame, command=self.chat_display.yview)
        self.chat_display.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.chat_display.pack(side="left", fill="both", expand=True)

        self.context_menu = tk.Menu(self.root, tearoff=0)
        self.selected_msg = None
        self.chat_display.bind("<Button-3>", self.on_chat_right_click)

        # --- Direct Messages Tab ---
        dm_top = ttk.Frame(self.dm_tab)
        dm_top.pack(side="top", fill="x", padx=6, pady=(6, 4))

        ttk.Label(dm_top, text="Direct Message To (Username):", font=("Sans", 9, "bold")).pack(side="left")
        self.dm_target_var = tk.StringVar()
        ttk.Entry(dm_top, textvariable=self.dm_target_var, width=22).pack(side="left", padx=8)

        dm_input_frame = ttk.Frame(self.dm_tab)
        dm_input_frame.pack(side="bottom", fill="x", padx=6, pady=6)

        self.dm_entry = ttk.Entry(dm_input_frame, font=("Sans", 10))
        self.dm_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.dm_entry.bind("<Return>", lambda e: self.send_dm())

        ttk.Button(dm_input_frame, text="Send DM", command=self.send_dm).pack(side="right")

        dm_chat_frame = ttk.Frame(self.dm_tab)
        dm_chat_frame.pack(side="top", fill="both", expand=True, padx=6, pady=(2, 0))

        self.dm_display = tk.Text(
            dm_chat_frame, wrap="word", state="disabled", bg="#1a1d24", fg="#f0f0f0",
            font=("Sans", 10), padx=12, pady=10, relief="flat"
        )
        dm_scroll = ttk.Scrollbar(dm_chat_frame, command=self.dm_display.yview)
        self.dm_display.configure(yscrollcommand=dm_scroll.set)
        dm_scroll.pack(side="right", fill="y")
        self.dm_display.pack(side="left", fill="both", expand=True)
        # --- Profile & PIN Tab ---
        pf = ttk.Frame(self.profile_tab)
        pf.pack(fill="both", expand=True, padx=20, pady=18)

        ttk.Label(pf, text=f"Account & Profile Settings (v{CLIENT_VERSION})", font=("Sans", 13, "bold")).grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 12)
        )

        ttk.Label(pf, text="Username:", font=("Sans", 10)).grid(row=1, column=0, sticky="w", pady=6)
        initial_user = self.username if self.username else f"User_{random.randint(100, 999)}"
        self.user_var = tk.StringVar(value=initial_user)
        ttk.Entry(pf, textvariable=self.user_var, width=22).grid(row=1, column=1, sticky="w", padx=10, pady=6)

        ttk.Label(pf, text="Account PIN / Password:", font=("Sans", 10)).grid(row=2, column=0, sticky="w", pady=6)
        self.pin_var = tk.StringVar(value=self.pin)
        ttk.Entry(pf, textvariable=self.pin_var, show="*", width=22).grid(row=2, column=1, sticky="w", padx=10, pady=6)

        ttk.Label(pf, text="Name Color (#XXXXXX):", font=("Sans", 10)).grid(row=3, column=0, sticky="w", pady=6)
        self.color_var = tk.StringVar(value=self.name_color)
        ttk.Entry(pf, textvariable=self.color_var, width=14).grid(row=3, column=1, sticky="w", padx=10, pady=6)
        ttk.Button(pf, text="Pick Color...", command=self.open_color_picker).grid(row=3, column=2, sticky="w", pady=6)

        ttk.Label(pf, text="Preview:", font=("Sans", 10)).grid(row=4, column=0, sticky="w", pady=10)
        preview_box = tk.Frame(pf, bg="#1e1e1e", padx=12, pady=8)
        preview_box.grid(row=4, column=1, columnspan=2, sticky="w", padx=10, pady=10)

        self.preview_user = tk.Label(
            preview_box, text=f"{format_display_name(initial_user)}: ", fg=self.name_color, bg="#1e1e1e", font=("Sans", 10, "bold")
        )
        self.preview_user.pack(side="left")
        tk.Label(preview_box, text="Hello world!", fg="#f0f0f0", bg="#1e1e1e", font=("Sans", 10)).pack(side="left")

        self.user_var.trace_add("write", lambda *a: self.update_preview())
        self.color_var.trace_add("write", lambda *a: self.update_preview())

        btn_row = ttk.Frame(pf)
        btn_row.grid(row=5, column=0, columnspan=3, sticky="w", pady=12)

        self.save_btn = ttk.Button(
            btn_row, text="Login / Register", command=lambda: self.save_profile(update_color=False)
        )
        self.save_btn.pack(side="left", padx=(0, 8))

        self.color_save_btn = ttk.Button(
            btn_row, text="Update Color", command=lambda: self.save_profile(update_color=True)
        )
        self.color_save_btn.pack(side="left", padx=(0, 8))

        ttk.Button(
            btn_row,
            text="Check for Updates",
            command=lambda: threading.Thread(target=self.check_for_updates, args=(False,), daemon=True).start(),
        ).pack(side="left")

        self.status_label = ttk.Label(pf, text="Enter a username and 4+ character PIN to start chatting.", foreground="#555555")
        self.status_label.grid(row=6, column=0, columnspan=3, sticky="w")

        self.delete_acct_btn = tk.Button(
            pf,
            text="Delete Account",
            fg="#FF0000",
            activeforeground="#FF0000",
            font=("Sans", 9, "bold"),
            padx=12,
            pady=4,
            command=self.delete_account,
        )
        self.delete_acct_btn.grid(row=7, column=0, columnspan=2, sticky="w", pady=(18, 0))

        self.render_room_tabs()

    def check_for_updates(self, silent=True):
        try:
            res = self.session.get(f"{BASE_URL}/version", timeout=4)
            if not res.ok:
                if not silent:
                    self.root.after(0, lambda: messagebox.showerror("Update Check", "Could not reach update server."))
                return

            data = res.json()
            latest = str(data.get("client_version", CLIENT_VERSION)).strip()
            if parse_version(latest) <= parse_version(CLIENT_VERSION):
                if not silent:
                    self.root.after(0, lambda: messagebox.showinfo("Up to Date", f"You are running the latest version (v{CLIENT_VERSION})."))
                return

            is_win = sys.platform.startswith("win")
            dl_url = data.get("win_url", "") if is_win else data.get("linux_url", "")
            if not dl_url:
                if not silent:
                    self.root.after(0, lambda: messagebox.showinfo("Update Available", f"Version v{latest} is available, but no download URL is configured yet."))
                return

            self.root.after(0, self._prompt_and_install_update, latest, dl_url)
        except Exception as e:
            if not silent:
                self.root.after(0, lambda: messagebox.showerror("Update Error", str(e)))

    def _prompt_and_install_update(self, latest_ver, dl_url):
        ask = messagebox.askyesno(
            "Update Available",
            f"VoltChat v{latest_ver} is available (you have v{CLIENT_VERSION}).\n\nDownload and restart now?",
        )
        if not ask:
            return

        self.status_label.config(text=f"Downloading v{latest_ver}...", foreground="#5865f2")
        self.notebook.select(self.profile_tab)

        def _download_and_swap():
            try:
                is_win = sys.platform.startswith("win")
                if is_win:
                    if not getattr(sys, "frozen", False):
                        self.root.after(0, lambda: messagebox.showinfo("Source Mode", "Running from .py script—pull latest chatclient.py to update."))
                        return
                    current_bin = sys.executable
                else:
                    current_bin = os.environ.get("APPIMAGE") or (sys.executable if getattr(sys, "frozen", False) else None)
                    if not current_bin:
                        self.root.after(0, lambda: messagebox.showinfo("Source Mode", "Running from .py script—pull latest chatclient.py to update."))
                        return

                tmp_bin = current_bin + ".new"
                with self.session.get(dl_url, stream=True, timeout=30) as r:
                    r.raise_for_status()
                    with open(tmp_bin, "wb") as f:
                        for chunk in r.iter_content(chunk_size=65536):
                            if chunk:
                                f.write(chunk)

                if is_win:
                    bat_path = os.path.join(os.path.dirname(current_bin), "voltchat_update.bat")
                    with open(bat_path, "w", encoding="utf-8") as bat:
                        bat.write(
                            f'@echo off\n'
                            f'timeout /t 2 /nobreak > nul\n'
                            f'move /y "{tmp_bin}" "{current_bin}"\n'
                            f'start "" "{current_bin}"\n'
                            f'del "%~f0"\n'
                        )
                    self.running = False
                    subprocess.Popen(["cmd", "/c", bat_path], creationflags=subprocess.CREATE_NO_WINDOW)
                    self.root.after(0, self.root.destroy)
                else:
                    os.chmod(tmp_bin, 0o755)
                    os.replace(tmp_bin, current_bin)
                    self.running = False
                    subprocess.Popen([current_bin])
                    self.root.after(0, self.root.destroy)

            except Exception as e:
                self.root.after(0, lambda: messagebox.showerror("Update Failed", f"Could not install update:\n{e}"))

        threading.Thread(target=_download_and_swap, daemon=True).start()
    def render_room_tabs(self):
        for w in self.room_tabs_frame.winfo_children():
            w.destroy()

        for code in self.rooms:
            is_active = code == self.active_room
            bg_col = "#393c43" if is_active else "#202225"
            fg_col = "#ffffff" if is_active else "#8e9297"

            row = tk.Frame(self.room_tabs_frame, bg=bg_col)
            row.pack(fill="x", pady=1)

            btn = tk.Button(
                row, text=f"# {code}", command=lambda c=code: self.switch_room(c),
                bg=bg_col, fg=fg_col, activebackground="#393c43", activeforeground="#ffffff",
                relief="flat", anchor="w", font=("Monospace", 9, "bold" if is_active else "normal"), padx=6, pady=3
            )
            btn.pack(side="left", fill="x", expand=True)

            if code != "GLOBAL00":
                close_btn = tk.Button(
                    row, text="×", command=lambda c=code: self.remove_room(c),
                    bg=bg_col, fg="#8e9297", activeforeground="#ff5555", relief="flat", font=("Sans", 9, "bold"), padx=4
                )
                close_btn.pack(side="right")

    def add_room_from_entry(self):
        code = self.new_room_var.get().strip().upper()
        if not ROOM_PATTERN.match(code):
            messagebox.showerror("Invalid Room Code", "Enter an 8-character Base-36 code (A-Z, 0-9).")
            return
        self.new_room_var.set("")
        if code not in self.rooms:
            self.rooms.append(code)
            self.room_histories[code] = []
        self.switch_room(code)
        self.save_local_config()

    def add_random_room(self):
        code = generate_room_code()
        self.rooms.append(code)
        self.room_histories[code] = []
        self.switch_room(code)
        self.save_local_config()

    def remove_room(self, code):
        if code in self.rooms and code != "GLOBAL00":
            self.rooms.remove(code)
            if self.active_room == code:
                self.switch_room("GLOBAL00")
            else:
                self.render_room_tabs()
            self.save_local_config()

    def switch_room(self, code):
        self.active_room = code
        self.active_room_lbl.config(text=f"Room: {code}  (Right-click message to Report or Delete)")
        self.render_room_tabs()
        self.notebook.select(self.chat_tab)
        self.save_local_config()
        self.redraw_room_chat(code)

    def redraw_room_chat(self, code):
        self.chat_display.config(state="normal")
        self.chat_display.delete("1.0", "end")
        for m in self.room_histories.get(code, []):
            self._insert_room_msg(m)
        self.chat_display.config(state="disabled")
        self.chat_display.see("end")

    def _insert_room_msg(self, m):
        msg_id = m["id"]
        user = m.get("user", "User")
        color = m.get("color", "#00C8FF")
        text = m.get("text", "")
        if not HEX_PATTERN.match(color):
            color = "#00C8FF"

        color_tag = f"color_{color.lower()}"
        msg_tag = f"msgid_{msg_id}"

        self.chat_display.tag_configure(color_tag, foreground=color, font=("Sans", 10, "bold"))
        display_name = format_display_name(user)

        self.chat_display.insert("end", f"{display_name}: ", (color_tag, msg_tag))
        self.chat_display.insert("end", f"{text}\n", (msg_tag,))

    def on_chat_right_click(self, event):
        if not self.authenticated:
            return
        index = self.chat_display.index(f"@{event.x},{event.y}")
        tags = self.chat_display.tag_names(index)
        msg_id = None
        for t in tags:
            if t.startswith("msgid_"):
                msg_id = int(t.split("_")[1])
                break
        if msg_id is None:
            return

        target_msg = next((m for m in self.room_histories.get(self.active_room, []) if m["id"] == msg_id), None)
        if not target_msg:
            return

        self.selected_msg = target_msg
        self.context_menu.delete(0, "end")

        if target_msg["user"].lower() == self.username.lower():
            self.context_menu.add_command(label="Delete Message", command=self.delete_selected_message)
        else:
            self.context_menu.add_command(
                label=f"Report {format_display_name(target_msg['user'])}", command=self.report_selected_message
            )

        self.context_menu.tk_popup(event.x_root, event.y_root)

    def delete_selected_message(self):
        if not self.selected_msg:
            return
        msg_id = self.selected_msg["id"]

        def _del():
            try:
                res = self.session.post(
                    f"{BASE_URL}/delete_message",
                    json={"id": msg_id, "user": self.username, "pin": self.pin},
                    timeout=3,
                )
                if not res.ok:
                    self.root.after(0, lambda: messagebox.showerror("Error", "Could not delete message."))
            except Exception as e:
                self.root.after(0, lambda: messagebox.showerror("Connection Error", str(e)))

        threading.Thread(target=_del, daemon=True).start()

    def report_selected_message(self):
        if not self.selected_msg:
            return
        m = self.selected_msg
        reason = simpledialog.askstring(
            "Report Message",
            f"Report {format_display_name(m['user'])} for:\n\"{m['text']}\"\n\nEnter reason:",
            parent=self.root,
        )
        if reason is None:
            return
        reason = reason.strip() or "Inappropriate message"

        def _rep():
            try:
                res = self.session.post(
                    f"{BASE_URL}/report_message",
                    json={
                        "reporter": self.username,
                        "pin": self.pin,
                        "offender": m["user"],
                        "room_code": self.active_room,
                        "message_text": m["text"],
                        "reason": reason,
                    },
                    timeout=3,
                )
                if res.ok:
                    self.root.after(0, lambda: messagebox.showinfo("Reported", "Report sent to the admin inbox."))
                else:
                    self.root.after(0, lambda: messagebox.showerror("Error", "Failed to send report."))
            except Exception as e:
                self.root.after(0, lambda: messagebox.showerror("Connection Error", str(e)))

        threading.Thread(target=_rep, daemon=True).start()

    def update_online_sidebar(self, users):
        if users == self.online_users:
            return
        self.online_users = users
        for w in self.online_list_frame.winfo_children():
            w.destroy()

        for u in users:
            uname = u.get("username", "User")
            ucol = u.get("color", "#00C8FF")
            if not HEX_PATTERN.match(ucol):
                ucol = "#00C8FF"

            row = tk.Frame(self.online_list_frame, bg="#202225")
            row.pack(fill="x", pady=2)

            swatch = tk.Frame(row, width=16, height=16, bg=ucol)
            swatch.pack(side="left", padx=(4, 6))

            lbl = tk.Button(
                row, text=format_display_name(uname), command=lambda target=uname: self.open_dm_with(target),
                bg="#202225", fg=ucol, activebackground="#2f3136", activeforeground="#ffffff",
                relief="flat", anchor="w", font=("Sans", 9, "bold"), padx=2, pady=1
            )
            lbl.pack(side="left", fill="x", expand=True)

    def open_dm_with(self, target_user):
        if not self.authenticated:
            messagebox.showwarning("Login Required", "Save your Profile & PIN first.")
            return
        self.dm_target_var.set(target_user)
        self.notebook.select(self.dm_tab)
        self.dm_entry.focus_set()

    def open_color_picker(self):
        chosen = colorchooser.askcolor(color=self.name_color, title="Choose Name Color")
        if chosen and chosen[1]:
            self.color_var.set(chosen[1].upper())

    def update_preview(self):
        name = self.user_var.get().strip()[:20] or "User"
        color = self.color_var.get().strip()
        self.preview_user.config(text=f"{format_display_name(name)}: ")
        if HEX_PATTERN.match(color):
            self.preview_user.config(fg=color)
    def save_profile(self, update_color=False, silent=False):
        new_user = self.user_var.get().strip()[:20]
        new_pin = self.pin_var.get().strip()
        new_color = self.color_var.get().strip().upper()

        if not new_user:
            if not silent:
                messagebox.showerror("Invalid Username", "Username cannot be empty.")
            return
        if len(new_pin) < 4:
            if not silent:
                messagebox.showerror("Invalid PIN", "PIN / Password must be at least 4 characters.")
            return
        if not HEX_PATTERN.match(new_color):
            if not silent:
                messagebox.showerror("Invalid Color", "Color must be a valid #XXXXXX hex code.")
            return

        self.save_btn.config(state="disabled")
        self.color_save_btn.config(state="disabled")
        self.status_label.config(text="Verifying account & PIN...", foreground="#555555")

        def _auth():
            try:
                res = self.session.post(
                    f"{BASE_URL}/auth_profile",
                    json={
                        "username": new_user,
                        "pin": new_pin,
                        "color": new_color,
                        "update_color": update_color,
                        "room_code": self.active_room,
                    },
                    timeout=4,
                )
                data = res.json()
                if res.ok and data.get("ok"):
                    switched_user = self.username.lower() != new_user.lower()
                    self.username = data.get("username", new_user)
                    self.pin = new_pin
                    self.name_color = data.get("color", new_color).upper()
                    self.authenticated = True
                    if switched_user:
                        self.last_dm_id = 0
                    self.save_local_config()
                    self.root.after(0, self._on_auth_success, switched_user)
                else:
                    err = data.get("error", "Authentication failed.")
                    is_banned = bool(data.get("banned", False))
                    self.root.after(0, self._on_auth_error, err, silent, is_banned)
            except Exception as e:
                self.root.after(0, self._on_auth_error, f"Connection error: {e}", silent, False)

        threading.Thread(target=_auth, daemon=True).start()

    def _on_auth_success(self, switched_user=False):
        self.save_btn.config(state="normal")
        self.color_save_btn.config(state="normal")
        self.color_var.set(self.name_color)
        self.update_preview()
        self.sidebar_swatch.config(bg=self.name_color)
        self.sidebar_user_lbl.config(text=format_display_name(self.username), fg=self.name_color)
        self.sidebar_sub_lbl.config(text=f"{self.name_color} • Online")
        if switched_user:
            self.dm_display.config(state="normal")
            self.dm_display.delete("1.0", "end")
            self.dm_display.config(state="disabled")
        self.status_label.config(text=f"Logged in as {format_display_name(self.username)} ({self.name_color})!", foreground="green")
        self.redraw_room_chat(self.active_room)
        self.notebook.select(self.chat_tab)
        self.msg_entry.focus_set()

    def _on_auth_error(self, err, silent=False, is_banned=False):
        self.save_btn.config(state="normal")
        self.color_save_btn.config(state="normal")
        first_line = err.splitlines()[0] if err else "Authentication failed."
        self.status_label.config(text=first_line, foreground="red")
        if is_banned:
            self.sidebar_user_lbl.config(text="BANNED", fg="#ff5555")
            self.sidebar_sub_lbl.config(text="Account suspended")
        if not silent or is_banned:
            messagebox.showerror("Account Banned" if is_banned else "Profile Error", err)

    def delete_account(self):
        target_user = self.username if self.authenticated else self.user_var.get().strip()[:20]
        target_pin = self.pin if self.authenticated else self.pin_var.get().strip()

        if not target_user or len(target_pin) < 4:
            messagebox.showwarning("Missing Credentials", "Enter your Username and PIN above first to delete your account.")
            return

        confirm = messagebox.askyesno(
            "Delete Account",
            f"Are you sure you want to permanently delete '{target_user}' and ALL of your past room messages and DMs?\n\nThis cannot be undone.",
            icon="warning",
        )
        if not confirm:
            return

        self.delete_acct_btn.config(state="disabled")
        self.status_label.config(text="Deleting account and messages...", foreground="#FF0000")

        def _del_acct():
            try:
                res = self.session.post(
                    f"{BASE_URL}/delete_account",
                    json={"username": target_user, "pin": target_pin},
                    timeout=4,
                )
                data = res.json()
                if res.ok and data.get("ok"):
                    self.root.after(0, self._on_account_deleted, target_user)
                else:
                    err = data.get("error", "Could not delete account.")
                    self.root.after(0, self._on_delete_error, err)
            except Exception as e:
                self.root.after(0, self._on_delete_error, f"Connection error: {e}")

        threading.Thread(target=_del_acct, daemon=True).start()

    def _on_account_deleted(self, deleted_user):
        self.delete_acct_btn.config(state="normal")
        self.authenticated = False
        self.username = ""
        self.pin = ""
        self.pin_var.set("")
        self.last_dm_id = 0
        self.save_local_config()

        for r in self.room_histories:
            self.room_histories[r] = [
                m for m in self.room_histories[r] if m.get("user", "").lower() != deleted_user.lower()
            ]

        self.sidebar_user_lbl.config(text="Not Logged In", fg="#ffffff")
        self.sidebar_sub_lbl.config(text="Account Deleted")
        self.dm_display.config(state="normal")
        self.dm_display.delete("1.0", "end")
        self.dm_display.config(state="disabled")
        self.redraw_room_chat(self.active_room)
        self.status_label.config(text=f"Account '{deleted_user}' and all messages deleted.", foreground="#FF0000")
        messagebox.showinfo("Account Deleted", f"Account '{deleted_user}' and all past messages/DMs were permanently deleted.")

    def _on_delete_error(self, err):
        self.delete_acct_btn.config(state="normal")
        self.status_label.config(text=err, foreground="#FF0000")
        messagebox.showerror("Delete Failed", err)

    def _handle_banned_kick(self, reason="", offending_msg="", remaining="", strikes=0):
        if not self.authenticated:
            return
        self.authenticated = False
        self.sidebar_user_lbl.config(text="BANNED", fg="#ff5555")
        self.sidebar_sub_lbl.config(text=f"Strike {strikes}/3" if strikes else "Account suspended")
        self.notebook.select(self.profile_tab)

        if int(strikes or 0) >= 3:
            self.username = ""
            self.pin = ""
            self.pin_var.set("")
            self.save_local_config()
            details = "Strike 3/3: Your account and messages have been permanently deleted, and your IP is no longer allowed to create an account."
        else:
            dur_txt = f" ({remaining} remaining)" if remaining else ""
            strike_txt = f"Strike {strikes}/3{dur_txt}: " if strikes else ""
            details = f"{strike_txt}Your account has been banned by an admin."

        if reason:
            details += f"\n\nReason: {reason}"
        if offending_msg:
            details += f'\nOffending message: "{offending_msg}"'

        self.status_label.config(text=f"Banned (Strike {strikes}/3): {reason or 'Suspended by admin'}", foreground="red")
        messagebox.showerror("Account Banned", details)
    def append_dm(self, sender, recipient, color, text):
        if not HEX_PATTERN.match(color):
            color = "#00C8FF"
        is_mine = self.authenticated and (sender.lower() == self.username.lower())
        tag = f"color_{color.lower()}"
        self.dm_display.tag_configure(tag, foreground=color, font=("Sans", 10, "bold"))

        self.dm_display.config(state="normal")
        prefix = f"[To {format_display_name(recipient)}] " if is_mine else "[From] "
        self.dm_display.insert("end", prefix)
        self.dm_display.insert("end", f"{format_display_name(sender)}: ", tag)
        self.dm_display.insert("end", f"{text}\n")
        self.dm_display.config(state="disabled")
        self.dm_display.see("end")

    def send_message(self):
        if not self.authenticated:
            messagebox.showwarning("Login Required", "Set your Username & PIN in the Profile tab first.")
            self.notebook.select(self.profile_tab)
            return

        text = self.msg_entry.get().strip()
        if not text:
            return
        self.msg_entry.delete(0, "end")
        room = self.active_room

        def _post():
            try:
                if text == "/clear":
                    self.session.post(f"{BASE_URL}/clear", json={"room_code": room}, timeout=3)
                    self.room_histories[room] = []
                    self.root.after(0, lambda: self.redraw_room_chat(room))
                    return

                res = self.session.post(
                    f"{BASE_URL}/send",
                    json={"room_code": room, "user": self.username, "pin": self.pin, "color": self.name_color, "text": text},
                    timeout=3,
                )
                if res.status_code == 403:
                    d = res.json()
                    self.root.after(
                        0,
                        self._handle_banned_kick,
                        d.get("ban_reason", ""),
                        d.get("ban_message", ""),
                        d.get("ban_remaining", ""),
                        d.get("strikes", 0),
                    )
            except Exception:
                pass

        threading.Thread(target=_post, daemon=True).start()

    def send_dm(self):
        if not self.authenticated:
            messagebox.showwarning("Login Required", "Set your Username & PIN in the Profile tab first.")
            self.notebook.select(self.profile_tab)
            return

        target = self.dm_target_var.get().strip()[:20]
        text = self.dm_entry.get().strip()
        if not target or not text:
            return
        self.dm_entry.delete(0, "end")

        def _post_dm():
            try:
                res = self.session.post(
                    f"{BASE_URL}/send_dm",
                    json={"sender": self.username, "pin": self.pin, "sender_color": self.name_color, "recipient": target, "text": text},
                    timeout=3,
                )
                if res.status_code == 403:
                    d = res.json()
                    self.root.after(
                        0,
                        self._handle_banned_kick,
                        d.get("ban_reason", ""),
                        d.get("ban_message", ""),
                        d.get("ban_remaining", ""),
                        d.get("strikes", 0),
                    )
            except Exception:
                pass

        threading.Thread(target=_post_dm, daemon=True).start()

    def poll_server(self):
        while self.running:
            room = self.active_room
            try:
                hb = self.session.post(
                    f"{BASE_URL}/heartbeat",
                    json={
                        "query": "Anything yet?",
                        "username": self.username if self.authenticated else "",
                        "color": self.name_color,
                        "room_code": room,
                    },
                    timeout=3,
                )
                if hb.status_code == 403:
                    d = hb.json()
                    if d.get("banned"):
                        self.root.after(
                            0,
                            self._handle_banned_kick,
                            d.get("ban_reason", ""),
                            d.get("ban_message", ""),
                            d.get("ban_remaining", ""),
                            d.get("strikes", 0),
                        )
                elif hb.ok:
                    self.root.after(0, self.update_online_sidebar, hb.json().get("online", []))
            except Exception:
                pass

            try:
                res = self.session.get(f"{BASE_URL}/messages", params={"room_code": room}, timeout=3)
                if res.ok:
                    msgs = res.json().get("messages", [])
                    if msgs != self.room_histories.get(room):
                        self.room_histories[room] = msgs
                        if self.active_room == room:
                            self.root.after(0, self.redraw_room_chat, room)
            except Exception:
                pass

            if self.authenticated:
                try:
                    dm_res = self.session.get(
                        f"{BASE_URL}/dms", params={"user": self.username, "pin": self.pin, "after": self.last_dm_id}, timeout=3
                    )
                    if dm_res.ok:
                        for d in dm_res.json().get("dms", []):
                            self.last_dm_id = d["id"]
                            self.root.after(
                                0,
                                self.append_dm,
                                d.get("sender", "User"),
                                d.get("recipient", "User"),
                                d.get("sender_color", "#00C8FF"),
                                d.get("text", ""),
                            )
                except Exception:
                    pass

            time.sleep(0.9)

    def on_close(self):
        self.running = False
        self.save_local_config()
        if self.authenticated:
            try:
                self.session.post(f"{BASE_URL}/logout", json={"username": self.username}, timeout=1.5)
            except Exception:
                pass
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    app = ChatApp(root)
    root.mainloop()
