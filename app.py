"""LLMDict – A sleek dictionary app powered by CustomTkinter."""

import customtkinter as ctk
import sqlite3
import threading
from tkinter import messagebox

import db
import llm

# ── Theme ───────────────────────────────────────────────────────────────────

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# Colour palette
BG_DARK   = "#020617"
BG_PANEL  = "#0f172a"
BG_CARD   = "#1e293b" 
ACCENT    = "#e2e8f0"
TEXT_PRI  = "#f8fafc"
TEXT_SEC  = "#94a3b8"
TXT_PHLD  = "#64748b"
ENTRY_BG  = "#334155"
ENTRY_BRD = "#2563eb"
HOVER     = "#7c3aed"
TEXT_ACC  = "#000000"


class App(ctk.CTk):
    """Main application window."""

    WIDTH = 1200
    HEIGHT = 720

    def __init__(self) -> None:
        super().__init__()

        # ── Window setup ────────────────────────────────────────────────
        self.title("LLMDict")
        self.geometry(f"{self.WIDTH}x{self.HEIGHT}")
        self.minsize(900, 520)
        self.configure(fg_color=BG_DARK)

        db.init_db()

        self._selected_word_id: int | None = None
        # Track inline editing state (only one card editable at a time)
        self._editing_card_id: int | None = None
        self._editing_widgets: dict | None = None
        # Track if a definition was generated (for Generate/Retry button)
        self._definition_generated: bool = False
        self._generating_definition: bool = False

        # Tooltip for new conversation button
        self.tooltip_label: ctk.CTkLabel | None = None
        self.tooltip_after_id: str | None = None

        # LLM warmup state
        self._llm_ready: bool = False

        # ── Layout: two equal columns ───────────────────────────────────
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._build_dictionary_panel()
        self._build_ai_panel()
        self._refresh_word_list()

        # Start LLM warmup in background
        self._start_llm_warmup()

    # ════════════════════════════════════════════════════════════════════
    #  LEFT COLUMN – Dictionary
    # ════════════════════════════════════════════════════════════════════

    def _build_dictionary_panel(self) -> None:
        panel = ctk.CTkFrame(self, fg_color=BG_PANEL, corner_radius=16)
        panel.grid(row=0, column=0, padx=(16, 8), pady=16, sticky="nsew")
        panel.grid_rowconfigure(2, weight=1)
        panel.grid_columnconfigure(0, weight=1)

        # ── Header ──────────────────────────────────────────────────────
        # header = ctk.CTkLabel(
        #     panel,
        #     text="",
        #     font=ctk.CTkFont(size=22, weight="bold"),
        #     text_color=TEXT_PRI,
        #     anchor="w",
        # )
        # header.grid(row=0, column=0, padx=20, pady=(20, 6), sticky="w")

        # Inputs moved to bottom of the panel (see bottom input area)


        # ── Search bar ──────────────────────────────────────────────────
        self.search_entry = ctk.CTkEntry(
            panel,
            placeholder_text="🔍  Search words…",
            height=36,
            font=ctk.CTkFont(size=13),
            fg_color=ENTRY_BG,
            border_width=0,
            corner_radius=8,
            text_color=TEXT_PRI,
        )
        self.search_entry.grid(row=1, column=0, padx=16, pady=(8, 4), sticky="new")
        self.search_entry.bind("<KeyRelease>", lambda _: self._refresh_word_list())

        # ── Word list (scrollable) ──────────────────────────────────────
        self.word_list_frame = ctk.CTkScrollableFrame(
            panel,
            fg_color=BG_CARD,
            corner_radius=12,
            scrollbar_button_color=ACCENT,
            scrollbar_button_hover_color=HOVER,
        )
        self.word_list_frame.grid(row=2, column=0, padx=16, pady=(4, 8), sticky="nsew")
        panel.grid_rowconfigure(2, weight=1)
        self.word_list_frame.grid_columnconfigure(0, weight=1)

        # ── Bottom input area ──────────────────────────────────────────
        input_frame = ctk.CTkFrame(panel, fg_color=BG_CARD, corner_radius=12)
        input_frame.grid(row=3, column=0, padx=16, pady=(4, 16), sticky="ew")
        input_frame.grid_columnconfigure(0, weight=1)
        input_frame.grid_columnconfigure(1, weight=0)

        self.word_entry = ctk.CTkEntry(
            input_frame,
            placeholder_text="Word",
            placeholder_text_color=TXT_PHLD,
            height=40,
            font=ctk.CTkFont(size=14),
            fg_color=ENTRY_BG,
            border_width=0,
            corner_radius=8,
            text_color=TEXT_PRI,
        )
        self.word_entry.grid(row=0, column=0, columnspan=2, padx=12, pady=(12, 6), sticky="ew")
        self.word_entry.bind("<KeyRelease>", lambda _: self._update_generate_button_state())

        # Frame to hold definition textbox and generate button
        def_frame = ctk.CTkFrame(input_frame, fg_color="transparent")
        def_frame.grid(row=1, column=0, columnspan=2, padx=12, pady=(0, 8), sticky="ew")
        def_frame.grid_columnconfigure(0, weight=1)

        self.def_entry = ctk.CTkTextbox(
            def_frame,
            height=80,
            font=ctk.CTkFont(size=13),
            fg_color=ENTRY_BG,
            border_width=0,
            corner_radius=8,
            text_color=TEXT_PRI,
            wrap="word",
        )
        self.def_entry.grid(row=0, column=0, sticky="ew")
        self.def_entry.bind("<KeyRelease>", self._on_definition_edited)

        # Generate button positioned at top right of definition area
        self.generate_btn = ctk.CTkButton(
            def_frame,
            text="Generate",
            width=80,
            height=26,
            corner_radius=6,
            fg_color=ACCENT,
            text_color=TEXT_ACC,
            hover_color=HOVER,
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._on_generate_definition,
            state="normal",
        )
        # Don't place it initially - will be shown/hidden by _update_generate_button_state()

        send_btn = ctk.CTkButton(
            input_frame,
            text="Send",
            width=90,
            height=36,
            corner_radius=8,
            fg_color=ACCENT,
            text_color=TEXT_ACC,
            hover_color=HOVER,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._on_add,
        )
        send_btn.grid(row=2, column=1, padx=(0, 12), pady=(0, 12), sticky="e")

    # ════════════════════════════════════════════════════════════════════
    #  RIGHT COLUMN – AI Assistant (placeholder)
    # ════════════════════════════════════════════════════════════════════

    def _build_ai_panel(self) -> None:
        panel = ctk.CTkFrame(self, fg_color=BG_PANEL, corner_radius=16)
        panel.grid(row=0, column=1, padx=(8, 16), pady=16, sticky="nsew")
        panel.grid_rowconfigure(1, weight=1)
        panel.grid_columnconfigure(0, weight=1)

        # ── Header ──────────────────────────────────────────────────────
        header_frame = ctk.CTkFrame(panel, fg_color="transparent")
        header_frame.grid(row=0, column=0, padx=20, pady=(10, 6), sticky="ew")
        header_frame.grid_columnconfigure(0, weight=1)

        header_label = ctk.CTkLabel(
            header_frame,
            text="",
            font=ctk.CTkFont(size=22, weight="bold"),
            text_color=TEXT_PRI,
            anchor="w",
        )
        header_label.grid(row=0, column=0, sticky="w")

        self.new_conversation_btn = ctk.CTkButton(
            header_frame,
            text="🔄",
            width=30,
            height=30,
            corner_radius=8,
            fg_color=ACCENT,
            text_color=TEXT_ACC,
            hover_color=HOVER,
            font=ctk.CTkFont(size=14),
            command=self._on_new_conversation,
        )
        self.new_conversation_btn.grid(row=0, column=1, padx=(10, 0))
        # Tooltip
        self.new_conversation_btn.bind("<Enter>", self._on_button_enter)
        self.new_conversation_btn.bind("<Leave>", self._on_button_leave)

        # ── Chat display area ───────────────────────────────────────────
        self.chat_display = ctk.CTkTextbox(
            panel,
            font=ctk.CTkFont(size=13),
            fg_color=BG_CARD,
            border_width=0,
            corner_radius=12,
            text_color=TEXT_SEC,
            wrap="word",
            state="normal",
        )
        self.chat_display.grid(row=1, column=0, padx=16, pady=(8, 8), sticky="nsew")
        self.chat_display.insert("1.0", "⏳ Loading AI Assistant...\n\nPlease wait while the language model initializes.")
        self.chat_display.configure(state="disabled")

        # Tag for styling
        self.chat_display._textbox.tag_config("user", foreground=ACCENT)
        self.chat_display._textbox.tag_config("assistant", foreground=TEXT_PRI)
        self.chat_display._textbox.tag_config("status", foreground=TEXT_SEC)

        # ── Input area at the bottom ────────────────────────────────────
        input_frame = ctk.CTkFrame(panel, fg_color="transparent")
        input_frame.grid(row=2, column=0, padx=16, pady=(0, 16), sticky="ew")
        input_frame.grid_columnconfigure(0, weight=1)

        self.ai_input = ctk.CTkEntry(
            input_frame,
            placeholder_text="Type a message…",
            height=42,
            font=ctk.CTkFont(size=14),
            fg_color=ENTRY_BG,
            border_width=0,
            corner_radius=10,
            text_color=TEXT_PRI,
            state="disabled",  # Initially disabled until warmup completes
        )
        self.ai_input.grid(row=0, column=0, padx=(0, 8), sticky="ew")
        self.ai_input.bind("<Return>", lambda _: self._on_ai_send())

        self.ai_send_btn = ctk.CTkButton(
            input_frame,
            text="Send",
            width=80,
            height=42,
            corner_radius=10,
            fg_color=ACCENT,
            text_color=TEXT_ACC,
            hover_color=HOVER,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._on_ai_send,
            state="disabled",  # Initially disabled until warmup completes
        )
        self.ai_send_btn.grid(row=0, column=1)

    # ════════════════════════════════════════════════════════════════════
    #  Event handlers
    # ════════════════════════════════════════════════════════════════════

    def _on_add(self) -> None:
        word = self.word_entry.get().strip()
        definition = self.def_entry.get("1.0", "end").strip()
        if not word or not definition:
            messagebox.showwarning("Missing fields", "Please enter both a word and a definition.")
            return
        try:
            db.add_word(word, definition)
        except sqlite3.IntegrityError:
            messagebox.showerror("Duplicate", f'"{word}" already exists in your dictionary.')
            return
        self._clear_inputs()
        self._refresh_word_list()

    def _on_update(self) -> None:
        if self._selected_word_id is None:
            messagebox.showinfo("No selection", "Click a word in the list first to edit it.")
            return
        word = self.word_entry.get().strip()
        definition = self.def_entry.get("1.0", "end").strip()
        if not word or not definition:
            messagebox.showwarning("Missing fields", "Please enter both a word and a definition.")
            return
        db.update_word(self._selected_word_id, word, definition)
        self._clear_inputs()
        self._refresh_word_list()

    def _on_delete(self) -> None:
        if self._selected_word_id is None:
            messagebox.showinfo("No selection", "Click a word in the list first to delete it.")
            return
        db.delete_word(self._selected_word_id)
        self._clear_inputs()
        self._refresh_word_list()

    def _on_ai_send(self) -> None:
        """Send the user message to the LLM in a background thread."""
        # Check if LLM is ready
        if not self._llm_ready:
            return
            
        msg = self.ai_input.get().strip()
        if not msg:
            return

        # Show user message
        self.chat_display.configure(state="normal")
        self.chat_display.insert("end", "\n")
        self.chat_display.insert("end", f"You: {msg}\n", "user")
        self.chat_display.insert("end", "AI: ", "assistant")
        self.chat_display.configure(state="disabled")
        self.chat_display.see("end")
        self.ai_input.delete(0, "end")

        # Store the start position for streaming
        self._ai_response_start = self.chat_display.index("end-1c")

        # Disable send button while generating
        self._set_ai_input_enabled(False)

        # Run generation in a background thread
        threading.Thread(target=self._generate_reply, args=(msg,), daemon=True).start()

    def _generate_reply(self, user_message: str) -> None:
        """Run LLM inference off the main thread, streaming tokens to UI."""
        try:
            for token in llm.ask_stream(user_message):
                # Schedule UI update on the main thread for each token
                self.after(0, self._append_token, token)
            # Signal completion
            self.after(0, self._finish_reply)
        except Exception as exc:
            error_msg = f"(Error: {exc})"
            self.after(0, self._append_token, error_msg)
            self.after(0, self._finish_reply)

    def _append_token(self, token: str) -> None:
        """Append a single token to the chat display."""
        self.chat_display.configure(state="normal")
        self.chat_display.insert("end", token, "assistant")
        self.chat_display.configure(state="disabled")
        self.chat_display.see("end")

    def _finish_reply(self) -> None:
        """Finalize the AI reply and re-enable input."""
        self.chat_display.configure(state="normal")
        self.chat_display.insert("end", "\n")
        self.chat_display.configure(state="disabled")
        self.chat_display.see("end")
        self._set_ai_input_enabled(True)

    def _set_ai_input_enabled(self, enabled: bool) -> None:
        """Toggle the AI input + send button."""
        state = "normal" if enabled else "disabled"
        self.ai_input.configure(state=state)
        self.ai_send_btn.configure(state=state)

    def _on_new_conversation(self) -> None:
        """Clear the chat display and start a new conversation."""
        self.chat_display.configure(state="normal")
        self.chat_display.delete("1.0", "end")
        self.chat_display.insert("1.0", "⏳ Warming up AI Assistant...\n\nPlease wait a moment.")
        self.chat_display.configure(state="disabled")
        
        # Disable input during warmup
        self._llm_ready = False
        self._set_ai_input_enabled(False)
        
        # Start warmup in background
        self._start_llm_warmup()

    def _on_button_enter(self, event) -> None:
        """Start timer to show tooltip."""
        self.tooltip_after_id = self.after(2000, lambda: self._show_tooltip("If the model starts to get dumb, start a new conversation"))

    def _on_button_leave(self, event) -> None:
        """Cancel tooltip timer and hide if shown."""
        if self.tooltip_after_id is not None:
            self.after_cancel(self.tooltip_after_id)
            self.tooltip_after_id = None
        self._hide_tooltip()

    def _show_tooltip(self, text: str) -> None:
        """Show a tooltip near the button."""
        if self.tooltip_label is not None:
            return
        x = self.new_conversation_btn.winfo_rootx() + self.new_conversation_btn.winfo_width() // 2
        y = self.new_conversation_btn.winfo_rooty() - 30
        self.tooltip_label = ctk.CTkLabel(
            self,
            text=text,
            font=ctk.CTkFont(size=11),
            fg_color=BG_DARK,
            text_color=TEXT_PRI,
            corner_radius=6,
            padx=8,
            pady=4,
        )
        self.tooltip_label.place(x=x, y=y, anchor="center")

    def _hide_tooltip(self) -> None:
        """Hide the tooltip."""
        if self.tooltip_label is not None:
            self.tooltip_label.destroy()
            self.tooltip_label = None

    def _start_llm_warmup(self) -> None:
        """Start LLM warmup in a background thread."""
        threading.Thread(target=self._warmup_llm, daemon=True).start()

    def _warmup_llm(self) -> None:
        """Warm up the LLM and update UI when ready."""
        try:
            llm.warmup()
            self.after(0, self._on_warmup_complete)
        except Exception as exc:
            error_msg = f"Failed to initialize AI: {exc}"
            self.after(0, self._on_warmup_error, error_msg)

    def _on_warmup_complete(self) -> None:
        """Called when warmup completes successfully."""
        self._llm_ready = True
        self.chat_display.configure(state="normal")
        self.chat_display.delete("1.0", "end")
        self.chat_display.insert("1.0", "Welcome to LLMDict AI!\n\n"
                                        "You can ask me to:\n\n"
                                        "•  Define a word — e.g. \"What does 'ephemeral' mean?\"\n"
                                        "•  Find synonyms — e.g. \"Synonyms for happy\"\n"
                                        "•  Search your dictionary — e.g. \"Do I have any words about time?\"\n\n"
                                        "Type a message below to get started.\n"
                                        "If you notice the chat getting dumb, click the 🔄 button to start a new conversation.\n")
        self.chat_display.configure(state="disabled")
        self._set_ai_input_enabled(True)

    def _on_warmup_error(self, error_msg: str) -> None:
        """Called when warmup fails."""
        self.chat_display.configure(state="normal")
        self.chat_display.delete("1.0", "end")
        self.chat_display.insert("1.0", f"❌ {error_msg}\n\nPlease restart the application.")
        self.chat_display.configure(state="disabled")

    # ════════════════════════════════════════════════════════════════════
    #  Helpers
    # ════════════════════════════════════════════════════════════════════

    def _clear_inputs(self) -> None:
        self._selected_word_id = None
        self.word_entry.delete(0, "end")
        self.def_entry.delete("1.0", "end")
        self._definition_generated = False
        self._update_generate_button_state()

    def _refresh_word_list(self) -> None:
        """Rebuild the scrollable word list from the database."""
        for widget in self.word_list_frame.winfo_children():
            widget.destroy()

        query = self.search_entry.get().strip() if hasattr(self, "search_entry") else ""
        words = db.search_words(query) if query else db.get_all_words()

        if not words:
            empty = ctk.CTkLabel(
                self.word_list_frame,
                text="No words yet — add one above!",
                font=ctk.CTkFont(size=13),
                text_color=TEXT_SEC,
            )
            empty.grid(row=0, column=0, pady=30)
            return

        for idx, entry in enumerate(words):
            self._create_word_card(idx, entry)

    def _create_word_card(self, idx: int, entry: dict) -> None:
        card = ctk.CTkFrame(
            self.word_list_frame,
            fg_color=BG_PANEL,
            corner_radius=10,
            height=72,
        )
        card.grid(row=idx, column=0, padx=4, pady=3, sticky="ew")
        card.grid_columnconfigure(0, weight=1)
        card.grid_columnconfigure(1, minsize=100)

        word_label = ctk.CTkLabel(
            card,
            text=entry["word"],
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=TEXT_PRI,
            anchor="w",
        )
        word_label.grid(row=0, column=0, padx=12, pady=(8, 0), sticky="w")

        # Truncate long definitions for the card
        short_def = entry["definition"]
        if len(short_def) > 100:
            short_def = short_def[:97] + "…"

        def_label = ctk.CTkLabel(
            card,
            text=short_def,
            font=ctk.CTkFont(size=12),
            text_color=TEXT_SEC,
            anchor="w",
            wraplength=400,
        )
        def_label.grid(row=1, column=0, padx=12, pady=(0, 8), sticky="w")

        # Actions (Update above Delete) on the right
        actions_frame = ctk.CTkFrame(card, fg_color="transparent")
        actions_frame.grid(row=0, column=1, rowspan=2, padx=(0, 12), pady=6, sticky="ne")

        # Inline editing helpers
        def _cancel_current_edit():
            # If another card is being edited, refresh to reset it
            if getattr(self, "_editing_card_id", None) is not None:
                self._editing_card_id = None
                self._editing_widgets = None
                self._refresh_word_list()

        def start_edit():
            # Ensure only one edit at a time
            _cancel_current_edit()
            self._editing_card_id = entry["id"]

            # Hide labels
            word_label.grid_forget()
            def_label.grid_forget()

            # Create inline editors
            word_edit = ctk.CTkEntry(
                card,
                font=ctk.CTkFont(size=14),
                fg_color=ENTRY_BG,
                border_width=0,
                corner_radius=6,
                text_color=TEXT_PRI,
            )
            word_edit.insert(0, entry["word"])
            word_edit.grid(row=0, column=0, padx=12, pady=(8, 0), sticky="ew")

            def_edit = ctk.CTkTextbox(
                card,
                height=56,
                font=ctk.CTkFont(size=12),
                fg_color=ENTRY_BG,
                border_width=0,
                corner_radius=6,
                text_color=TEXT_PRI,
                wrap="word",
            )
            def_edit.insert("1.0", entry["definition"])
            def_edit.grid(row=1, column=0, padx=12, pady=(0, 8), sticky="ew")

            # Change buttons to Accept/Cancel
            edit_btn.configure(text="Accept", fg_color=ACCENT, hover_color=HOVER)
            del_btn.configure(text="Cancel", fg_color="#7f8c8d", hover_color=HOVER)

            # Save editing widgets so we can access them in accept/cancel
            self._editing_widgets = {"word_edit": word_edit, "def_edit": def_edit}

        def accept_edit():
            widgets = getattr(self, "_editing_widgets", None)
            if not widgets:
                return
            new_word = widgets["word_edit"].get().strip()
            new_def = widgets["def_edit"].get("1.0", "end").strip()
            if not new_word or not new_def:
                messagebox.showwarning("Missing fields", "Please enter both a word and a definition.")
                return
            try:
                db.update_word(entry["id"], new_word, new_def)
            except sqlite3.IntegrityError:
                messagebox.showerror("Duplicate", f'"{new_word}" already exists in your dictionary.')
                return

            # Update the UI in-place to return the card to normal state
            widgets["word_edit"].destroy()
            widgets["def_edit"].destroy()

            # Update the labels with new content
            word_label.configure(text=new_word)
            short_def = new_def
            if len(short_def) > 100:
                short_def = short_def[:97] + "…"
            def_label.configure(text=short_def)

            word_label.grid(row=0, column=0, padx=12, pady=(8, 0), sticky="w")
            def_label.grid(row=1, column=0, padx=12, pady=(0, 8), sticky="w")

            # Restore button styles/text
            edit_btn.configure(text="Update", fg_color="#0f3460", hover_color=HOVER)
            del_btn.configure(text="Delete", fg_color="#2d2d3f", hover_color="#c0392b")

            # Clear editing state
            self._editing_card_id = None
            self._editing_widgets = None
            self._clear_inputs()

            # If the word text changed, re-run refresh to keep ordering/search consistent
            if new_word.lower() != entry["word"].lower():
                self._refresh_word_list()

        def cancel_edit():
            # Reset editing state and refresh to restore original labels
            self._editing_card_id = None
            self._editing_widgets = None
            self._refresh_word_list()

        edit_btn = ctk.CTkButton(
            actions_frame,
            text="Update",
            width=80,
            height=28,
            corner_radius=6,
            fg_color="#0f3460",
            hover_color=HOVER,
            font=ctk.CTkFont(size=11, weight="bold"),
            command=lambda: (start_edit() if getattr(self, "_editing_card_id", None) != entry["id"] else accept_edit()),
        )
        edit_btn.pack(side="top", pady=(0, 6))

        del_btn = ctk.CTkButton(
            actions_frame,
            text="Delete",
            width=80,
            height=28,
            corner_radius=6,
            fg_color="#2d2d3f",
            hover_color="#c0392b",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=lambda: (cancel_edit() if getattr(self, "_editing_card_id", None) == entry["id"] else (db.delete_word(entry["id"]), self._clear_inputs(), self._refresh_word_list())),
        )
        del_btn.pack(side="top")

        # Make the left side of the card clickable (not the buttons)
        for widget in (card, word_label, def_label):
            widget.bind("<Button-1>", lambda _, e=entry: self._select_word(e))
            widget.configure(cursor="hand2")

    def _select_word(self, entry: dict) -> None:
        """Load a word into the input fields for editing."""
        self._selected_word_id = entry["id"]
        self.word_entry.delete(0, "end")
        self.word_entry.insert(0, entry["word"])
        self.def_entry.delete("1.0", "end")
        self.def_entry.insert("1.0", entry["definition"])
        self._definition_generated = False
        self._update_generate_button_state()

    def _on_definition_edited(self, event) -> None:
        """Called when user types in the definition field."""
        # If user manually edits a generated definition, reset the flag
        if self._definition_generated:
            self._definition_generated = False
        self._update_generate_button_state()

    def _update_generate_button_state(self) -> None:
        """Update the generate button's visibility and text based on input state."""
        word = self.word_entry.get().strip()
        definition = self.def_entry.get("1.0", "end").strip()
        
        # Hide if no word or currently generating
        if not word or self._generating_definition:
            self.generate_btn.place_forget()
            return
        
        # If definition was auto-generated, show "Retry" and keep visible
        if self._definition_generated and definition:
            self.generate_btn.place(in_=self.def_entry, relx=1.0, rely=0.0, x=-8, y=8, anchor="ne")
            self.generate_btn.configure(state="normal", text="Retry")
            return
        
        # If user manually typed definition, hide button and reset
        if definition and not self._definition_generated:
            self.generate_btn.place_forget()
            self.generate_btn.configure(text="Generate")
            return
        
        # No definition: show "Generate"
        self.generate_btn.place(in_=self.def_entry, relx=1.0, rely=0.0, x=-8, y=8, anchor="ne")
        self.generate_btn.configure(state="normal", text="Generate")

    def _on_generate_definition(self) -> None:
        """Generate a definition for the word using the LLM."""
        word = self.word_entry.get().strip()
        if not word:
            return
        
        # Check if LLM is ready
        if not self._llm_ready:
            messagebox.showinfo("AI Not Ready", "Please wait for the AI to finish loading.")
            return
        
        # Clear existing definition if this is a retry
        if self._definition_generated:
            self.def_entry.delete("1.0", "end")
        
        # Mark as generating
        self._generating_definition = True
        self.generate_btn.place(in_=self.def_entry, relx=1.0, rely=0.0, x=-8, y=8, anchor="ne")
        self.generate_btn.configure(state="normal", text="...")
        
        # Run generation in background thread
        threading.Thread(target=self._generate_definition_worker, args=(word,), daemon=True).start()

    def _generate_definition_worker(self, word: str) -> None:
        """Worker thread to generate definition."""
        try:
            definition = llm.generate_definition(word)
            # Update UI on main thread
            self.after(0, self._on_definition_generated, definition)
        except Exception as exc:
            error_msg = f"Error generating definition: {exc}"
            self.after(0, self._on_definition_generation_error, error_msg)

    def _on_definition_generated(self, definition: str) -> None:
        """Called when definition generation completes."""
        # Insert the definition
        self.def_entry.delete("1.0", "end")
        self.def_entry.insert("1.0", definition)
        
        # Mark as generated so button shows "Retry" and stays enabled
        self._generating_definition = False
        self._definition_generated = True
        self._update_generate_button_state()

    def _on_definition_generation_error(self, error_msg: str) -> None:
        """Called when definition generation fails."""
        messagebox.showerror("Generation Error", error_msg)
        self._generating_definition = False
        self._update_generate_button_state()


if __name__ == "__main__":
    app = App()
    app.mainloop()
