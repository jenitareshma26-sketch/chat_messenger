from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import messagebox
from typing import Any


class ScrollableFrame(tk.Frame):
    def __init__(self, parent: tk.Widget, bg: str) -> None:
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.scrollbar = tk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg)

        self.inner_window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        self.inner.bind("<Configure>", self._on_frame_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)

        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    def _on_frame_configure(self, _event: tk.Event) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event: tk.Event) -> None:
        self.canvas.itemconfig(self.inner_window, width=event.width)

    def _on_mousewheel(self, event: tk.Event) -> None:
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")


class ChatUI(tk.Tk):
    LIGHT_THEME = {
        "window_bg": "#ECE5DD",
        "left_bg": "#F0F2F5",
        "header_bg": "#075E54",
        "header_fg": "#FFFFFF",
        "search_bg": "#FFFFFF",
        "search_fg": "#2B2B2B",
        "sent_bubble": "#DCF8C6",
        "recv_bubble": "#FFFFFF",
        "chat_bg": "#ECE5DD",
        "input_bg": "#FFFFFF",
        "input_fg": "#1F1F1F",
        "button_bg": "#128C7E",
        "button_fg": "#FFFFFF",
        "contact_name": "#1A1A1A",
        "contact_sub": "#5F6A6A",
        "divider": "#D7D7D7",
    }

    DARK_THEME = {
        "window_bg": "#121B22",
        "left_bg": "#1E2A33",
        "header_bg": "#0B3D36",
        "header_fg": "#F5F5F5",
        "search_bg": "#24313A",
        "search_fg": "#E6E6E6",
        "sent_bubble": "#1F6F5F",
        "recv_bubble": "#2D3B45",
        "chat_bg": "#121B22",
        "input_bg": "#24313A",
        "input_fg": "#F4F4F4",
        "button_bg": "#0FA58F",
        "button_fg": "#FFFFFF",
        "contact_name": "#F1F5F7",
        "contact_sub": "#B6C1C7",
        "divider": "#2E3D47",
    }

    def __init__(self, client: Any) -> None:
        super().__init__()
        self.client = client
        self.client.on_disconnect = self._on_disconnected
        self.client.on_connection_change = self._on_connection_change

        self.title("PyWhats - Desktop Chat")
        self.geometry("1180x760")
        self.minsize(980, 620)

        self.theme_name = "light"
        self.theme = dict(self.LIGHT_THEME)

        self.user: dict[str, Any] | None = None
        self.contacts: list[dict[str, Any]] = []
        self.contacts_by_id: dict[int, dict[str, Any]] = {}
        self.histories: dict[int, list[dict[str, Any]]] = {}
        self.active_chat_user_id: int | None = None
        self.typing_after_id: str | None = None
        self.search_after_id: str | None = None

        self._build_auth_screen()
        self.after(200, self._auto_connect_from_config)

        self.after(100, self._poll_network_events)

    def _build_auth_screen(self) -> None:
        self.configure(bg=self.theme["window_bg"])
        self.auth_frame = tk.Frame(self, bg=self.theme["window_bg"])
        self.auth_frame.pack(fill="both", expand=True)

        panel = tk.Frame(self.auth_frame, bg="#FFFFFF", padx=28, pady=22)
        panel.place(relx=0.5, rely=0.5, anchor="center", width=500, height=620)

        title = tk.Label(
            panel,
            text="PyWhats",
            bg="#FFFFFF",
            fg="#075E54",
            font=("Segoe UI Semibold", 28),
        )
        title.pack(pady=(6, 2))

        subtitle = tk.Label(
            panel,
            text="Secure Desktop Messaging",
            bg="#FFFFFF",
            fg="#54656F",
            font=("Segoe UI", 11),
        )
        subtitle.pack(pady=(0, 16))

        server_wrap = tk.Frame(panel, bg="#F7F9FA", padx=10, pady=10)
        server_wrap.pack(fill="x", pady=(0, 14))

        tk.Label(
            server_wrap,
            text="Server Connection",
            bg="#F7F9FA",
            fg="#203237",
            font=("Segoe UI Semibold", 10),
            anchor="w",
        ).pack(fill="x")

        host_port_row = tk.Frame(server_wrap, bg="#F7F9FA")
        host_port_row.pack(fill="x", pady=(6, 0))

        self.server_host_var = tk.StringVar(value=self.client.host)
        self.server_port_var = tk.StringVar(value=str(self.client.port))
        self.connection_status_var = tk.StringVar(value="Disconnected")

        self.server_host_entry = tk.Entry(
            host_port_row,
            textvariable=self.server_host_var,
            bg="#FFFFFF",
            fg="#1E1E1E",
            relief="solid",
            bd=1,
            font=("Segoe UI", 10),
        )
        self.server_host_entry.pack(side="left", fill="x", expand=True, ipady=6)

        self.server_port_entry = tk.Entry(
            host_port_row,
            textvariable=self.server_port_var,
            width=9,
            bg="#FFFFFF",
            fg="#1E1E1E",
            relief="solid",
            bd=1,
            font=("Segoe UI", 10),
        )
        self.server_port_entry.pack(side="left", padx=(8, 0), ipady=6)

        self.connect_btn = tk.Button(
            server_wrap,
            text="Connect",
            bg="#128C7E",
            fg="#FFFFFF",
            activebackground="#0F7A6D",
            activeforeground="#FFFFFF",
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            command=self._connect_to_server,
        )
        self.connect_btn.pack(anchor="e", pady=(8, 4), ipadx=10, ipady=4)

        self.connection_status_label = tk.Label(
            server_wrap,
            textvariable=self.connection_status_var,
            bg="#F7F9FA",
            fg="#C0392B",
            font=("Segoe UI", 9),
            anchor="w",
        )
        self.connection_status_label.pack(fill="x")

        tab_row = tk.Frame(panel, bg="#FFFFFF")
        tab_row.pack(fill="x", pady=(0, 18))

        self.login_tab_btn = tk.Button(
            tab_row,
            text="Login",
            bg="#075E54",
            fg="#FFFFFF",
            activebackground="#128C7E",
            activeforeground="#FFFFFF",
            relief="flat",
            font=("Segoe UI", 11, "bold"),
            command=lambda: self._switch_auth_mode("login"),
        )
        self.login_tab_btn.pack(side="left", fill="x", expand=True, padx=(0, 6), ipady=8)

        self.signup_tab_btn = tk.Button(
            tab_row,
            text="Sign Up",
            bg="#DDE2E5",
            fg="#2A2A2A",
            activebackground="#CCD5DA",
            activeforeground="#1B1B1B",
            relief="flat",
            font=("Segoe UI", 11, "bold"),
            command=lambda: self._switch_auth_mode("signup"),
        )
        self.signup_tab_btn.pack(side="left", fill="x", expand=True, padx=(6, 0), ipady=8)

        self.auth_mode = "login"

        self.display_name_var = tk.StringVar()
        self.username_var = tk.StringVar()
        self.password_var = tk.StringVar()
        self.remember_var = tk.BooleanVar(value=True)
        self.auth_status_var = tk.StringVar(value="")

        self.display_label = tk.Label(panel, text="Display Name", bg="#FFFFFF", fg="#334045", anchor="w", font=("Segoe UI", 10))
        self.display_entry = tk.Entry(panel, textvariable=self.display_name_var, font=("Segoe UI", 11), relief="flat", bg="#F7F9FA")

        self.user_label = tk.Label(panel, text="Username", bg="#FFFFFF", fg="#334045", anchor="w", font=("Segoe UI", 10))
        self.user_label.pack(fill="x")
        self.user_entry = tk.Entry(panel, textvariable=self.username_var, font=("Segoe UI", 11), relief="flat", bg="#F7F9FA")
        self.user_entry.pack(fill="x", ipady=8, pady=(4, 12))

        self.pass_label = tk.Label(panel, text="Password", bg="#FFFFFF", fg="#334045", anchor="w", font=("Segoe UI", 10))
        self.pass_label.pack(fill="x")
        self.pass_entry = tk.Entry(panel, textvariable=self.password_var, show="*", font=("Segoe UI", 11), relief="flat", bg="#F7F9FA")
        self.pass_entry.pack(fill="x", ipady=8, pady=(4, 14))

        remember_row = tk.Frame(panel, bg="#FFFFFF")
        remember_row.pack(fill="x", pady=(0, 16))
        remember_cb = tk.Checkbutton(
            remember_row,
            text="Remember me",
            variable=self.remember_var,
            bg="#FFFFFF",
            fg="#3E4B50",
            activebackground="#FFFFFF",
            activeforeground="#3E4B50",
            highlightthickness=0,
            font=("Segoe UI", 10),
        )
        remember_cb.pack(side="left")

        self.auth_btn = tk.Button(
            panel,
            text="Login",
            bg="#128C7E",
            fg="#FFFFFF",
            activebackground="#0F7A6D",
            activeforeground="#FFFFFF",
            relief="flat",
            font=("Segoe UI", 11, "bold"),
            command=self._submit_auth,
            state="disabled",
        )
        self.auth_btn.pack(fill="x", ipady=10)

        self.auth_status = tk.Label(
            panel,
            textvariable=self.auth_status_var,
            bg="#FFFFFF",
            fg="#C0392B",
            font=("Segoe UI", 9),
            wraplength=380,
            justify="left",
            anchor="w",
        )
        self.auth_status.pack(fill="x", pady=(10, 0))

        self._switch_auth_mode("login")

        self.bind("<Return>", lambda _e: self._submit_auth())

    def _switch_auth_mode(self, mode: str) -> None:
        self.auth_mode = mode
        if mode == "signup":
            self.login_tab_btn.configure(bg="#DDE2E5", fg="#2A2A2A")
            self.signup_tab_btn.configure(bg="#075E54", fg="#FFFFFF")
            self.display_label.pack(fill="x")
            self.display_entry.pack(fill="x", ipady=8, pady=(4, 12))
            self.auth_btn.configure(text="Create Account")
        else:
            self.login_tab_btn.configure(bg="#075E54", fg="#FFFFFF")
            self.signup_tab_btn.configure(bg="#DDE2E5", fg="#2A2A2A")
            self.display_label.pack_forget()
            self.display_entry.pack_forget()
            self.auth_btn.configure(text="Login")

        self.auth_status_var.set("")

    def _submit_auth(self) -> None:
        if not self.client.connected:
            self.auth_status_var.set("Connect to server first.")
            return

        username = self.username_var.get().strip()
        password = self.password_var.get().strip()
        remember = self.remember_var.get()

        if len(username) < 3:
            self.auth_status_var.set("Username must be at least 3 characters.")
            return
        if len(password) < 4:
            self.auth_status_var.set("Password must be at least 4 characters.")
            return

        self.auth_status_var.set("Connecting...")
        if self.auth_mode == "signup":
            display_name = self.display_name_var.get().strip() or username
            self.client.signup(username, password, display_name, remember)
        else:
            self.client.login(username, password, remember)

    def _auto_connect_from_config(self) -> None:
        self._connect_to_server(silent=True)

    def _connect_to_server(self, silent: bool = False) -> None:
        host = self.server_host_var.get().strip()
        port_raw = self.server_port_var.get().strip()

        if not host:
            self.connection_status_var.set("Disconnected (host required)")
            self.connection_status_label.configure(fg="#C0392B")
            return

        try:
            port = int(port_raw)
        except ValueError:
            self.connection_status_var.set("Disconnected (invalid port)")
            self.connection_status_label.configure(fg="#C0392B")
            return

        ok, detail = self.client.connect(host=host, port=port)
        if ok:
            self.client.save_config(host, port)
            self.client.try_resume_session()
            if not silent:
                self.auth_status_var.set("Connected. You can login now.")
        elif not silent:
            self.auth_status_var.set(detail)

    def _on_connection_change(self, connected: bool, detail: str) -> None:
        def _apply() -> None:
            self.connection_status_var.set(detail if detail else ("Connected" if connected else "Disconnected"))
            self.connection_status_label.configure(fg="#1A7F37" if connected else "#C0392B")
            if hasattr(self, "auth_btn"):
                self.auth_btn.configure(state="normal" if connected else "disabled")
            if hasattr(self, "msg_entry"):
                self.msg_entry.configure(state="normal" if connected else "disabled")

        self.after(0, _apply)

    def _build_chat_screen(self) -> None:
        self.auth_frame.destroy()
        self.configure(bg=self.theme["window_bg"])

        self.root_layout = tk.Frame(self, bg=self.theme["window_bg"])
        self.root_layout.pack(fill="both", expand=True)

        self.left_panel = tk.Frame(self.root_layout, bg=self.theme["left_bg"], width=345)
        self.left_panel.pack(side="left", fill="y")
        self.left_panel.pack_propagate(False)

        self.right_panel = tk.Frame(self.root_layout, bg=self.theme["chat_bg"])
        self.right_panel.pack(side="left", fill="both", expand=True)

        self._build_left_panel()
        self._build_right_panel()

    def _build_left_panel(self) -> None:
        top = tk.Frame(self.left_panel, bg=self.theme["header_bg"], height=68)
        top.pack(fill="x")
        top.pack_propagate(False)

        profile_chip = tk.Canvas(top, width=42, height=42, bg=self.theme["header_bg"], highlightthickness=0)
        profile_chip.create_oval(2, 2, 40, 40, fill="#B6D4CB", outline="")
        initial = (self.user.get("display_name", "U")[:1] if self.user else "U").upper()
        profile_chip.create_text(21, 21, text=initial, fill="#13413A", font=("Segoe UI", 12, "bold"))
        profile_chip.pack(side="left", padx=12, pady=12)

        top_text = tk.Frame(top, bg=self.theme["header_bg"])
        top_text.pack(side="left", fill="y")
        tk.Label(
            top_text,
            text=self.user.get("display_name", "") if self.user else "",
            bg=self.theme["header_bg"],
            fg=self.theme["header_fg"],
            font=("Segoe UI Semibold", 12),
        ).pack(anchor="w", pady=(12, 0))
        tk.Label(
            top_text,
            text="My Profile",
            bg=self.theme["header_bg"],
            fg="#D3EBE7",
            font=("Segoe UI", 9),
        ).pack(anchor="w")

        self.quick_add_btn = tk.Button(
            top,
            text="+",
            bg=self.theme["header_bg"],
            fg=self.theme["header_fg"],
            relief="flat",
            font=("Segoe UI", 13, "bold"),
            activebackground=self.theme["header_bg"],
            activeforeground=self.theme["header_fg"],
            command=self._open_add_contact_popup,
            padx=4,
        )
        self.quick_add_btn.pack(side="right")

        theme_btn = tk.Button(
            top,
            text="☾" if self.theme_name == "light" else "☀",
            bg=self.theme["header_bg"],
            fg=self.theme["header_fg"],
            relief="flat",
            font=("Segoe UI", 12, "bold"),
            activebackground=self.theme["header_bg"],
            activeforeground=self.theme["header_fg"],
            command=self._toggle_theme,
        )
        theme_btn.pack(side="right", padx=12)
        self.theme_btn = theme_btn

        search_wrap = tk.Frame(self.left_panel, bg=self.theme["left_bg"], padx=10, pady=10)
        search_wrap.pack(fill="x")

        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._on_search_changed())
        self.search_entry = tk.Entry(
            search_wrap,
            textvariable=self.search_var,
            bg=self.theme["search_bg"],
            fg=self.theme["search_fg"],
            relief="flat",
            font=("Segoe UI", 10),
            insertbackground=self.theme["search_fg"],
        )
        self.search_entry.pack(fill="x", ipady=8)

        add_wrap = tk.Frame(self.left_panel, bg=self.theme["left_bg"], padx=10, pady=0)
        add_wrap.pack(fill="x")

        self.add_contact_var = tk.StringVar()
        self.add_contact_status_var = tk.StringVar(value="")

        add_row = tk.Frame(add_wrap, bg=self.theme["left_bg"])
        add_row.pack(fill="x")

        self.add_contact_entry = tk.Entry(
            add_row,
            textvariable=self.add_contact_var,
            bg=self.theme["search_bg"],
            fg=self.theme["search_fg"],
            relief="flat",
            font=("Segoe UI", 10),
            insertbackground=self.theme["search_fg"],
        )
        self.add_contact_entry.pack(side="left", fill="x", expand=True, ipady=7, padx=(0, 6))
        self.add_contact_entry.bind("<Return>", lambda _e: self._add_contact())

        self.add_contact_btn = tk.Button(
            add_row,
            text="Add Contact",
            bg=self.theme["button_bg"],
            fg=self.theme["button_fg"],
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            activebackground=self.theme["button_bg"],
            activeforeground=self.theme["button_fg"],
            command=self._add_contact,
            padx=8,
        )
        self.add_contact_btn.pack(side="left")

        self.add_contact_status_label = tk.Label(
            add_wrap,
            textvariable=self.add_contact_status_var,
            bg=self.theme["left_bg"],
            fg="#B7410E",
            font=("Segoe UI", 8),
            anchor="w",
        )
        self.add_contact_status_label.pack(fill="x", pady=(4, 0))

        self.contacts_scroll = ScrollableFrame(self.left_panel, bg=self.theme["left_bg"])
        self.contacts_scroll.pack(fill="both", expand=True)

    def _build_right_panel(self) -> None:
        self.chat_header = tk.Frame(self.right_panel, bg=self.theme["header_bg"], height=68)
        self.chat_header.pack(fill="x")
        self.chat_header.pack_propagate(False)

        self.chat_with_var = tk.StringVar(value="Select a contact")
        self.chat_status_var = tk.StringVar(value="")

        tk.Label(
            self.chat_header,
            textvariable=self.chat_with_var,
            bg=self.theme["header_bg"],
            fg=self.theme["header_fg"],
            font=("Segoe UI Semibold", 13),
        ).pack(anchor="w", padx=18, pady=(10, 0))

        tk.Label(
            self.chat_header,
            textvariable=self.chat_status_var,
            bg=self.theme["header_bg"],
            fg="#D3EBE7",
            font=("Segoe UI", 9),
        ).pack(anchor="w", padx=18)

        self.remove_contact_btn = tk.Button(
            self.chat_header,
            text="Remove",
            bg=self.theme["header_bg"],
            fg="#E9F2F0",
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            activebackground=self.theme["header_bg"],
            activeforeground="#FFFFFF",
            command=self._remove_active_contact,
            state="disabled",
        )
        self.remove_contact_btn.place(relx=1.0, x=-18, y=22, anchor="e")

        self.messages_scroll = ScrollableFrame(self.right_panel, bg=self.theme["chat_bg"])
        self.messages_scroll.pack(fill="both", expand=True)

        self.typing_var = tk.StringVar(value="")
        typing_row = tk.Frame(self.right_panel, bg=self.theme["chat_bg"], height=20)
        typing_row.pack(fill="x")
        tk.Label(
            typing_row,
            textvariable=self.typing_var,
            bg=self.theme["chat_bg"],
            fg="#4E8C87",
            font=("Segoe UI", 9, "italic"),
        ).pack(anchor="w", padx=18)

        input_row = tk.Frame(self.right_panel, bg=self.theme["left_bg"], padx=10, pady=10)
        input_row.pack(fill="x")

        self.msg_entry = tk.Text(
            input_row,
            height=2,
            bg=self.theme["input_bg"],
            fg=self.theme["input_fg"],
            relief="flat",
            font=("Segoe UI", 11),
            insertbackground=self.theme["input_fg"],
            wrap="word",
        )
        self.msg_entry.pack(side="left", fill="both", expand=True, padx=(0, 10), ipady=6)
        self.msg_entry.bind("<KeyRelease>", self._on_typing)
        self.msg_entry.bind("<Return>", self._on_enter_send)

        send_btn = tk.Button(
            input_row,
            text="Send",
            bg=self.theme["button_bg"],
            fg=self.theme["button_fg"],
            relief="flat",
            font=("Segoe UI", 10, "bold"),
            activebackground=self.theme["button_bg"],
            activeforeground=self.theme["button_fg"],
            command=self._send_message,
            padx=18,
            pady=9,
        )
        send_btn.pack(side="right")

    def _toggle_theme(self) -> None:
        self.theme_name = "dark" if self.theme_name == "light" else "light"
        self.theme = dict(self.DARK_THEME if self.theme_name == "dark" else self.LIGHT_THEME)
        self.theme_btn.configure(text="☾" if self.theme_name == "light" else "☀")
        self._repaint_ui()

    def _repaint_ui(self) -> None:
        if not hasattr(self, "root_layout"):
            return
        self.configure(bg=self.theme["window_bg"])
        self.root_layout.configure(bg=self.theme["window_bg"])
        self.left_panel.configure(bg=self.theme["left_bg"])
        self.right_panel.configure(bg=self.theme["chat_bg"])
        self.chat_header.configure(bg=self.theme["header_bg"])
        self.messages_scroll.configure(bg=self.theme["chat_bg"])
        self.messages_scroll.canvas.configure(bg=self.theme["chat_bg"])
        self.messages_scroll.inner.configure(bg=self.theme["chat_bg"])
        self.msg_entry.configure(
            bg=self.theme["input_bg"],
            fg=self.theme["input_fg"],
            insertbackground=self.theme["input_fg"],
        )
        self.search_entry.configure(
            bg=self.theme["search_bg"],
            fg=self.theme["search_fg"],
            insertbackground=self.theme["search_fg"],
        )
        self.add_contact_entry.configure(
            bg=self.theme["search_bg"],
            fg=self.theme["search_fg"],
            insertbackground=self.theme["search_fg"],
        )
        self.add_contact_btn.configure(
            bg=self.theme["button_bg"],
            fg=self.theme["button_fg"],
            activebackground=self.theme["button_bg"],
            activeforeground=self.theme["button_fg"],
        )
        self.add_contact_status_label.configure(bg=self.theme["left_bg"])
        self.quick_add_btn.configure(
            bg=self.theme["header_bg"],
            fg=self.theme["header_fg"],
            activebackground=self.theme["header_bg"],
            activeforeground=self.theme["header_fg"],
        )
        self.remove_contact_btn.configure(
            bg=self.theme["header_bg"],
            activebackground=self.theme["header_bg"],
        )
        self.client.fetch_contacts(self.search_var.get().strip())
        self._render_active_conversation()

    def _open_add_contact_popup(self) -> None:
        if hasattr(self, "add_popup") and self.add_popup and self.add_popup.winfo_exists():
            self.add_popup.focus_set()
            return

        self.add_popup = tk.Toplevel(self)
        self.add_popup.title("Add Contact")
        self.add_popup.geometry("420x240")
        self.add_popup.minsize(420, 240)
        self.add_popup.resizable(False, False)
        self.add_popup.configure(bg=self.theme["left_bg"])
        self.add_popup.transient(self)
        self.add_popup.grab_set()

        wrap = tk.Frame(self.add_popup, bg=self.theme["left_bg"], padx=16, pady=16)
        wrap.pack(fill="both", expand=True)

        tk.Label(
            wrap,
            text="Add Contact by Username",
            bg=self.theme["left_bg"],
            fg=self.theme["contact_name"],
            font=("Segoe UI Semibold", 11),
            anchor="w",
        ).pack(fill="x")

        tk.Label(
            wrap,
            text="Type the exact username and click Add Contact",
            bg=self.theme["left_bg"],
            fg=self.theme["contact_sub"],
            font=("Segoe UI", 9),
            anchor="w",
        ).pack(fill="x", pady=(2, 8))

        current_add_value = self.add_contact_var.get().strip() if hasattr(self, "add_contact_var") else ""
        self.popup_add_var = tk.StringVar(value=current_add_value)
        self.popup_add_entry = tk.Entry(
            wrap,
            textvariable=self.popup_add_var,
            bg=self.theme["search_bg"],
            fg=self.theme["search_fg"],
            relief="solid",
            bd=1,
            font=("Segoe UI", 11),
            insertbackground=self.theme["search_fg"],
        )
        self.popup_add_entry.pack(fill="x", ipady=10, pady=(0, 12))
        self.popup_add_entry.bind("<Return>", lambda _e: self._submit_add_contact_from_popup())

        btn_row = tk.Frame(wrap, bg=self.theme["left_bg"])
        btn_row.pack(fill="x")

        tk.Button(
            btn_row,
            text="Add Contact",
            bg=self.theme["button_bg"],
            fg=self.theme["button_fg"],
            relief="solid",
            bd=1,
            font=("Segoe UI", 10, "bold"),
            activebackground=self.theme["button_bg"],
            activeforeground=self.theme["button_fg"],
            command=self._submit_add_contact_from_popup,
            padx=12,
            pady=8,
            cursor="hand2",
        ).pack(side="right")

        self.popup_status_var = tk.StringVar(value="")
        self.popup_status_label = tk.Label(
            wrap,
            textvariable=self.popup_status_var,
            bg=self.theme["left_bg"],
            fg="#B7410E",
            font=("Segoe UI", 9),
            anchor="w",
            wraplength=360,
        )
        self.popup_status_label.pack(fill="x", pady=(12, 0))

        self.popup_add_entry.focus_set()

    def _submit_add_contact_from_popup(self) -> None:
        username = self.popup_add_var.get().strip() if hasattr(self, "popup_add_var") else ""
        self.add_contact_var.set(username)
        self._add_contact()

    def _add_contact(self) -> None:
        username = self.add_contact_var.get().strip()
        if not username:
            self.add_contact_status_var.set("Enter a username")
            self.add_contact_status_label.configure(fg="#B7410E")
            return
        self.client.add_contact(username)

    def _remove_active_contact(self) -> None:
        if self.active_chat_user_id is None:
            return
        contact = self.contacts_by_id.get(self.active_chat_user_id)
        name = contact.get("display_name", "this contact") if contact else "this contact"
        if not messagebox.askyesno("Remove Contact", f"Remove {name} from your contacts?"):
            return
        self.client.remove_contact(self.active_chat_user_id)

    def _on_enter_send(self, event: tk.Event) -> str:
        if event.state & 0x0001:
            return "break"
        self._send_message()
        return "break"

    def _send_message(self) -> None:
        if self.active_chat_user_id is None:
            return
        raw = self.msg_entry.get("1.0", "end").strip()
        if not raw:
            return
        self.client.send_message(self.active_chat_user_id, raw)
        self.msg_entry.delete("1.0", "end")
        self.client.send_typing(self.active_chat_user_id, False)

    def _on_typing(self, _event: tk.Event) -> None:
        if self.active_chat_user_id is None:
            return
        text = self.msg_entry.get("1.0", "end").strip()
        is_typing = bool(text)
        self.client.send_typing(self.active_chat_user_id, is_typing)

        if self.typing_after_id:
            self.after_cancel(self.typing_after_id)
        self.typing_after_id = self.after(
            1200,
            lambda: self.client.send_typing(self.active_chat_user_id, False) if self.active_chat_user_id else None,
        )

    def _on_search_changed(self) -> None:
        if self.search_after_id:
            self.after_cancel(self.search_after_id)
        self.search_after_id = self.after(250, lambda: self.client.fetch_contacts(self.search_var.get().strip()))

    def _poll_network_events(self) -> None:
        while True:
            event = self.client.poll_event()
            if not event:
                break
            self._handle_server_event(event)

        self.after(90, self._poll_network_events)

    def _handle_server_event(self, packet: dict[str, Any]) -> None:
        event = packet.get("event")
        data = packet.get("data", {})

        if event == "auth_ok":
            self.user = data.get("user")
            token = data.get("remember_token") or ""
            self.client.save_session_token(token)
            self._build_chat_screen()
            self.client.fetch_contacts("")
            return

        if event == "auth_error":
            self.auth_status_var.set(data.get("message", "Authentication failed."))
            return

        if event == "force_logout":
            messagebox.showwarning("Logged Out", data.get("message", "Session ended."))
            self.destroy()
            return

        if event == "contacts":
            self.contacts = data.get("contacts", [])
            self.contacts_by_id = {int(c["id"]): c for c in self.contacts}
            self._render_contacts()
            self._refresh_chat_header_status()
            return

        if event == "add_contact_result":
            ok = bool(data.get("success", False))
            msg = str(data.get("message", ""))
            self.add_contact_status_var.set(msg)
            self.add_contact_status_label.configure(fg="#1A7F37" if ok else "#B7410E")
            if hasattr(self, "popup_status_var"):
                self.popup_status_var.set(msg)
            if hasattr(self, "popup_status_label"):
                self.popup_status_label.configure(fg="#1A7F37" if ok else "#B7410E")
            if ok:
                self.add_contact_var.set("")
                if hasattr(self, "popup_add_var"):
                    self.popup_add_var.set("")
                self.client.fetch_contacts(self.search_var.get().strip() if hasattr(self, "search_var") else "")
            return

        if event == "remove_contact_result":
            ok = bool(data.get("success", False))
            msg = str(data.get("message", ""))
            removed_id = int(data.get("contact_id", 0))
            self.add_contact_status_var.set(msg)
            self.add_contact_status_label.configure(fg="#1A7F37" if ok else "#B7410E")
            if ok:
                if self.active_chat_user_id == removed_id:
                    self.active_chat_user_id = None
                    self.chat_with_var.set("Select a contact")
                    self.chat_status_var.set("")
                    self.typing_var.set("")
                    self._render_active_conversation()
                self.client.fetch_contacts(self.search_var.get().strip() if hasattr(self, "search_var") else "")
            return

        if event == "history":
            with_user_id = int(data.get("with_user_id", 0))
            self.histories[with_user_id] = data.get("messages", [])
            if self.active_chat_user_id == with_user_id:
                self._render_active_conversation()
            return

        if event == "message":
            msg = data.get("message")
            if not msg:
                return
            sender_id = int(msg["sender_id"])
            receiver_id = int(msg["receiver_id"])
            chat_id = sender_id if self.user and sender_id != int(self.user["id"]) else receiver_id
            self.histories.setdefault(chat_id, []).append(msg)

            if self.active_chat_user_id == chat_id:
                self._render_message_bubble(msg)

            self.client.fetch_contacts(self.search_var.get().strip() if hasattr(self, "search_var") else "")
            return

        if event == "presence":
            uid = int(data.get("user_id", 0))
            if uid in self.contacts_by_id:
                self.contacts_by_id[uid]["is_online"] = bool(data.get("is_online", False))
                self.contacts_by_id[uid]["last_seen"] = data.get("last_seen")
                self._render_contacts()
                self._refresh_chat_header_status()
            return

        if event == "typing":
            from_uid = int(data.get("from_user_id", 0))
            is_typing = bool(data.get("is_typing", False))
            if self.active_chat_user_id == from_uid:
                self.typing_var.set("typing..." if is_typing else "")
            return

        if event == "error":
            print("Server error:", data.get("message"))

    def _render_contacts(self) -> None:
        if not hasattr(self, "contacts_scroll"):
            return

        for child in self.contacts_scroll.inner.winfo_children():
            child.destroy()

        contacts = list(self.contacts)
        if self.active_chat_user_id:
            contacts.sort(key=lambda c: 0 if int(c["id"]) == self.active_chat_user_id else 1)

        for contact in contacts:
            self._add_contact_row(contact)

    def _add_contact_row(self, contact: dict[str, Any]) -> None:
        cid = int(contact["id"])
        selected = cid == self.active_chat_user_id
        row_bg = "#DCEFEA" if selected and self.theme_name == "light" else (
            "#2A3A43" if selected else self.theme["left_bg"]
        )

        row = tk.Frame(self.contacts_scroll.inner, bg=row_bg, cursor="hand2")
        row.pack(fill="x")
        row.bind("<Button-1>", lambda _e, c=contact: self._open_chat(c))

        avatar = tk.Canvas(row, width=44, height=44, bg=row_bg, highlightthickness=0)
        avatar.create_oval(2, 2, 42, 42, fill="#9CC8C0", outline="")
        avatar.create_text(
            22,
            22,
            text=contact.get("display_name", "?")[:1].upper(),
            fill="#18463F",
            font=("Segoe UI", 11, "bold"),
        )
        avatar.pack(side="left", padx=10, pady=8)
        avatar.bind("<Button-1>", lambda _e, c=contact: self._open_chat(c))

        text_col = tk.Frame(row, bg=row_bg)
        text_col.pack(side="left", fill="x", expand=True, pady=10)

        head = tk.Frame(text_col, bg=row_bg)
        head.pack(fill="x")

        tk.Label(
            head,
            text=contact.get("display_name", ""),
            bg=row_bg,
            fg=self.theme["contact_name"],
            font=("Segoe UI Semibold", 10),
        ).pack(side="left", anchor="w")

        time_text = self._format_time(contact.get("last_message_time"))
        tk.Label(
            head,
            text=time_text,
            bg=row_bg,
            fg=self.theme["contact_sub"],
            font=("Segoe UI", 8),
        ).pack(side="right", padx=(0, 8))

        preview = (contact.get("last_message") or "No messages yet").replace("\n", " ")
        if len(preview) > 30:
            preview = preview[:30] + "..."

        status_dot = "● " if contact.get("is_online") else "○ "
        tk.Label(
            text_col,
            text=f"{status_dot}{preview}",
            bg=row_bg,
            fg=self.theme["contact_sub"],
            font=("Segoe UI", 9),
            anchor="w",
        ).pack(fill="x")

        divider = tk.Frame(self.contacts_scroll.inner, height=1, bg=self.theme["divider"])
        divider.pack(fill="x", padx=8)

    def _open_chat(self, contact: dict[str, Any]) -> None:
        self.active_chat_user_id = int(contact["id"])
        self.typing_var.set("")
        self.chat_with_var.set(contact.get("display_name", "Chat"))
        self._refresh_chat_header_status()

        self.client.fetch_history(self.active_chat_user_id)
        self._render_active_conversation()

    def _refresh_chat_header_status(self) -> None:
        if self.active_chat_user_id is None:
            self.chat_status_var.set("")
            self.remove_contact_btn.configure(state="disabled")
            return

        contact = self.contacts_by_id.get(self.active_chat_user_id)
        if not contact:
            self.chat_status_var.set("")
            self.remove_contact_btn.configure(state="disabled")
            return

        self.remove_contact_btn.configure(state="normal")

        if contact.get("is_online"):
            self.chat_status_var.set("Online")
        else:
            seen = contact.get("last_seen")
            self.chat_status_var.set(f"Last seen {self._format_last_seen(seen)}" if seen else "Offline")

    def _render_active_conversation(self) -> None:
        if not hasattr(self, "messages_scroll"):
            return

        for child in self.messages_scroll.inner.winfo_children():
            child.destroy()

        if self.active_chat_user_id is None:
            hint = tk.Label(
                self.messages_scroll.inner,
                text="Choose a contact to start chatting",
                bg=self.theme["chat_bg"],
                fg="#6A7478",
                font=("Segoe UI", 12),
                pady=30,
            )
            hint.pack()
            return

        history = self.histories.get(self.active_chat_user_id, [])
        for msg in history:
            self._render_message_bubble(msg)

        self.after(20, lambda: self.messages_scroll.canvas.yview_moveto(1.0))

    def _render_message_bubble(self, msg: dict[str, Any]) -> None:
        if not self.user or self.active_chat_user_id is None:
            return

        user_id = int(self.user["id"])
        is_sender = int(msg["sender_id"]) == user_id

        row = tk.Frame(self.messages_scroll.inner, bg=self.theme["chat_bg"])
        row.pack(fill="x", padx=14, pady=4)

        bubble_bg = self.theme["sent_bubble"] if is_sender else self.theme["recv_bubble"]

        bubble = tk.Frame(row, bg=bubble_bg, padx=10, pady=6)
        bubble.pack(anchor="e" if is_sender else "w")

        label = tk.Label(
            bubble,
            text=msg.get("content", ""),
            bg=bubble_bg,
            fg="#0F1419",
            wraplength=460,
            justify="left",
            font=("Segoe UI", 10),
        )
        label.pack(anchor="w")

        ts_label = tk.Label(
            bubble,
            text=self._format_time(msg.get("created_at")),
            bg=bubble_bg,
            fg="#5B6469",
            font=("Segoe UI", 8),
        )
        ts_label.pack(anchor="e", pady=(4, 0))

        self.after(10, lambda: self.messages_scroll.canvas.yview_moveto(1.0))

    @staticmethod
    def _format_time(raw: str | None) -> str:
        if not raw:
            return ""
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            return dt.strftime("%H:%M")
        except ValueError:
            return ""

    @staticmethod
    def _format_last_seen(raw: str | None) -> str:
        if not raw:
            return ""
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            return dt.strftime("%d %b %H:%M")
        except ValueError:
            return ""

    def _on_disconnected(self) -> None:
        def _notify() -> None:
            if hasattr(self, "chat_status_var") and self.user:
                self.chat_status_var.set("Disconnected")
            messagebox.showerror("Disconnected", "Lost connection to server.")

        self.after(0, _notify)

    def run(self) -> None:
        self.protocol("WM_DELETE_WINDOW", self._on_window_close)
        self.mainloop()

    def _on_window_close(self) -> None:
        self.client.logout()
        self.client.close()
        self.destroy()
