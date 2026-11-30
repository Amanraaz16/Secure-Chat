import sys
import socket
import threading
import re
import os
import base64
import mimetypes
import tempfile
import uuid
from datetime import datetime

from PySide6.QtCore import Qt, Signal, QObject, QTimer, QSize, QUrl, QPoint
from PySide6.QtGui import QColor, QPixmap, QDesktopServices, QFont
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QLineEdit,
    QPushButton,
    QLabel,
    QFrame,
    QScrollArea,
    QSizePolicy,
    QMessageBox,
    QInputDialog,
    QMenu,
    QFileDialog,
    QDialog,
    QGridLayout,
    QToolButton,
)


# ============================================================
# SERVER SETTINGS
# ============================================================

HOST = "127.0.0.1"
PORT = 8080


# ============================================================
# COLORS
# ============================================================

LIGHT_BLUE = "#0f766e"   # main accent (deep teal)
DARK_BLUE = "#0b5f59"    # accent when hovered / pressed


# ============================================================
# NETWORK SIGNALS
# ============================================================

class NetworkSignals(QObject):

    message_received = Signal(str)
    disconnected = Signal()


# ============================================================
# MESSAGE BUBBLE
# ============================================================

class MessageInput(QLineEdit):
    """QLineEdit that detects an image copied to the Windows clipboard."""
    image_pasted = Signal(str)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_V and event.modifiers() & Qt.ControlModifier:
            mime = QApplication.clipboard().mimeData()
            if mime.hasImage():
                image = QApplication.clipboard().image()
                if not image.isNull():
                    cache = os.path.join(tempfile.gettempdir(), "SecureChat")
                    os.makedirs(cache, exist_ok=True)
                    path = os.path.join(cache, f"pasted_{uuid.uuid4().hex}.png")
                    image.save(path, "PNG")
                    self.image_pasted.emit(path)
                    return
        super().keyPressEvent(event)


class MessageBubble(QFrame):
    def __init__(self, text, timestamp, is_me=False, dark_mode=False):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 3, 8, 3)
        bubble_layout = QVBoxLayout()
        bubble_layout.setContentsMargins(0, 0, 0, 0)
        bubble_layout.setSpacing(2)

        message_label = QLabel(text)
        message_label.setFont(emoji_font(11))
        message_label.setWordWrap(True)
        message_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        message_label.setMaximumWidth(500)
        time_label = QLabel(timestamp)
        time_label.setAlignment(Qt.AlignRight)

        if is_me:
            message_label.setStyleSheet("QLabel { background-color: #0f766e; color: white; border-radius: 13px; padding: 9px 13px; font-size: 14px; }")
            time_label.setStyleSheet("QLabel { color: #7f9096; font-size: 10px; background: transparent; padding: 0px; }")
            layout.addStretch(); bubble_layout.addWidget(message_label); bubble_layout.addWidget(time_label); layout.addLayout(bubble_layout)
        else:
            if dark_mode:
                message_label.setStyleSheet("QLabel { background-color: #16252b; color: #e6eeee; border: 1px solid #263a42; border-radius: 13px; padding: 9px 13px; font-size: 14px; }")
                time_label.setStyleSheet("QLabel { color: #7f9096; font-size: 10px; background: transparent; padding: 0px; }")
            else:
                message_label.setStyleSheet("QLabel { background-color: #ffffff; color: #1d2b2e; border: 1px solid #e6e1d6; border-radius: 13px; padding: 9px 13px; font-size: 14px; }")
                time_label.setStyleSheet("QLabel { color: #8a8f87; font-size: 10px; background: transparent; padding: 0px; }")
            bubble_layout.addWidget(message_label); bubble_layout.addWidget(time_label); layout.addLayout(bubble_layout); layout.addStretch()
        if is_emoji_only(text):
            message_label.setStyleSheet(message_label.styleSheet().replace("font-size: 14px", "font-size: 30px").replace("padding: 9px 13px", "padding: 4px 12px"))



# ============================================================
# FONTS
# ============================================================

EMOJI_FAMILIES = ["Segoe UI Emoji", "Apple Color Emoji", "Noto Color Emoji", "Segoe UI Symbol"]
UI_FAMILY = '"Segoe UI", "Inter", "Helvetica Neue", Arial, "Segoe UI Emoji", "Apple Color Emoji", "Noto Color Emoji", sans-serif'


def emoji_font(size=14):
    font = QFont()
    font.setFamilies(EMOJI_FAMILIES)
    font.setPointSize(size)
    return font


def is_emoji_only(text):
    """True for short messages that contain only emoji (shown larger, like in other chat apps)."""
    t = text.replace(" ", "")
    if not t or len(t) > 12:
        return False
    return all(ord(ch) > 0x2000 or ch in "\u200d\ufe0f" for ch in t)


EMOJI_GROUPS = [
    ("Smileys", ["😀","😃","😄","😁","😆","😅","😂","🤣","😊","😇","🙂","😉","😌","😍","🥰","😘","😋","😎","🤩","🥳","😏","🤔","😴","🤗","😢","😭","😡","🥺","😱","🙄"]),
    ("Gestures", ["👍","👎","👏","🙌","🙏","🤝","💪","👌","✌️","🤞","👋","🫡","☝️","👀","🧠"]),
    ("Hearts", ["❤️","🧡","💛","💚","💙","💜","🖤","🤍","💯","💔","💖","💫"]),
    ("Objects", ["🔥","⭐","✨","🌟","⚡","🎉","🎊","🚀","💡","🎯","✅","❌","📎","📚","💻","📱","🔒","🔑","☕","🍕"]),
]


class EmojiPicker(QFrame):
    """Small pop-up with a tidy grid of emoji, grouped by topic."""
    chosen = Signal(str)

    def __init__(self, parent=None, dark=False):
        super().__init__(parent, Qt.Popup)
        self.setObjectName("emojiPicker")
        bg, border, fg, hover, head = (
            ("#121c20", "#2a3b43", "#e6eeee", "#1f3239", "#7f9ba3") if dark
            else ("#ffffff", "#ddd7c9", "#1d2b2e", "#dff1ee", "#8a8f87")
        )
        self.setStyleSheet(
            "QFrame#emojiPicker { background: %s; border: 1px solid %s; border-radius: 14px; }"
            "QLabel { background: transparent; color: %s; font-size: 11px; font-weight: 600; letter-spacing: 1px; }"
            "QToolButton { background: transparent; border: none; border-radius: 9px; padding: 2px; }"
            "QToolButton:hover { background: %s; }" % (bg, border, head, hover)
        )
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 12)
        outer.setSpacing(4)
        cols = 8
        for name, items in EMOJI_GROUPS:
            outer.addWidget(QLabel(name.upper()))
            grid = QGridLayout()
            grid.setSpacing(2)
            for i, e in enumerate(items):
                b = QToolButton()
                b.setText(e)
                b.setFont(emoji_font(16))
                b.setFixedSize(38, 38)
                b.setCursor(Qt.PointingHandCursor)
                b.clicked.connect(lambda checked=False, x=e: self._pick(x))
                grid.addWidget(b, i // cols, i % cols)
            outer.addLayout(grid)

    def _pick(self, e):
        self.chosen.emit(e)
        self.close()


class ImageViewer(QDialog):
    def __init__(self, path, title="SecureChat Image", parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(800, 600)
        layout = QVBoxLayout(self)
        label = QLabel()
        label.setAlignment(Qt.AlignCenter)
        label.setPixmap(QPixmap(path).scaled(760, 520, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        layout.addWidget(label)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        layout.addWidget(close)


class FileBubble(QFrame):
    def __init__(self, filename, size_bytes, path, mime, timestamp, is_me=False, dark_mode=False, parent=None):
        super().__init__(parent)
        self.path = path
        self.filename = filename
        self.mime = mime or "application/octet-stream"
        self.dark_mode = dark_mode
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        card = QFrame()
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(12, 10, 12, 10)
        card_layout.setSpacing(6)
        title = QLabel(("🖼️ " if self.mime.startswith("image/") else "📄 ") + filename)
        title.setWordWrap(True)
        title.setMaximumWidth(420)
        size_label = QLabel(self.format_size(size_bytes) + "  •  " + timestamp)
        size_label.setStyleSheet("font-size: 10px; color: #7f8a88;")
        buttons = QHBoxLayout()
        open_btn = QPushButton("Open")
        save_btn = QPushButton("Save As")
        open_btn.clicked.connect(self.open_file)
        save_btn.clicked.connect(self.save_as)
        buttons.addWidget(open_btn); buttons.addWidget(save_btn)
        card_layout.addWidget(title); card_layout.addWidget(size_label); card_layout.addLayout(buttons)
        if is_me:
            card.setStyleSheet("QFrame { background: #0f766e; color: white; border-radius: 12px; } QPushButton { background: rgba(255,255,255,0.18); color: white; border: 1px solid rgba(255,255,255,0.35); border-radius: 7px; padding: 5px 10px; }")
            size_label.setStyleSheet("font-size: 10px; color: #d6efeb;")
            layout.addStretch()
            layout.addWidget(card)
        else:
            bg = "#16252b" if dark_mode else "#ffffff"
            fg = "#e6eeee" if dark_mode else "#1d2b2e"
            card.setStyleSheet(f"QFrame {{ background: {bg}; color: {fg}; border: 1px solid #e0dacd; border-radius: 12px; }} QLabel {{ border: none; background: transparent; color: {fg}; }} QPushButton {{ background: transparent; color: {fg}; border: 1px solid #b9c4c2; border-radius: 7px; padding: 5px 10px; }}")
            layout.addWidget(card)
            layout.addStretch()

    @staticmethod
    def format_size(n):
        if n < 1024: return f"{n} B"
        if n < 1024**2: return f"{n/1024:.1f} KB"
        if n < 1024**3: return f"{n/1024**2:.1f} MB"
        return f"{n/1024**3:.1f} GB"

    def open_file(self):
        if not os.path.exists(self.path):
            QMessageBox.warning(self, "File unavailable", "The temporary SecureChat copy is no longer available.")
            return
        if self.mime.startswith("image/"):
            ImageViewer(self.path, self.filename, self).exec()
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.path))

    def save_as(self):
        if not os.path.exists(self.path):
            QMessageBox.warning(self, "File unavailable", "The temporary SecureChat copy is no longer available.")
            return
        destination, _ = QFileDialog.getSaveFileName(self, "Save File As", self.filename, "All Files (*)")
        if not destination:
            return
        try:
            with open(self.path, "rb") as src, open(destination, "wb") as dst:
                dst.write(src.read())
            QMessageBox.information(self, "Saved", f"File saved to:\n{destination}")
        except Exception as e:
            QMessageBox.warning(self, "Save failed", str(e))


# ============================================================
# MAIN WINDOW
# ============================================================

class ChatWindow(QMainWindow):

    def __init__(self, username=None, password=None, account_id=None, existing_socket=None):

        super().__init__()

        # ====================================================
        # WINDOW
        # ====================================================

        self.setWindowTitle(
            "SecureChat"
        )

        self.resize(
            1100,
            720
        )

        # ====================================================
        # NETWORK
        # ====================================================

        self.sock = existing_socket

        self.running = True

        self.client_id = None

        # Logged-in account information
        self.account_username = username
        self.account_password = password
        self.account_id = account_id
        self.login_sent = existing_socket is not None
        self.authenticated = existing_socket is not None

        # ====================================================
        # CURRENT CHAT
        # ====================================================

        self.selected_user_id = None

        # ====================================================
        # CONVERSATIONS
        #
        # {
        #     1002: [
        #         {
        #             "sender": "me",
        #             "text": "Hello",
        #             "time": "16:30"
        #         }
        #     ]
        # }
        # ====================================================

        self.conversations = {}

        # ====================================================
        # LOCAL CONTACT NAMES
        #
        # THIS IS LOCAL ONLY.
        #
        # Example:
        #
        # 1002 -> Rahul
        #
        # Other users do NOT receive this information.
        # ====================================================

        self.contact_names = {}

        # ====================================================
        # UNREAD USERS
        # ====================================================

        self.unread_users = set()

        # Exact unread count per contact.
        self.unread_counts = {}

        # Users we have seen during this app session.
        # They stay in the sidebar when they go offline.
        self.known_users = set()

        # ====================================================
        # ONLINE USERS
        # ====================================================

        self.online_users = set()

        # ====================================================
        # THEME
        # ====================================================

        self.dark_mode = False

        # Phase 3.5 file transfer state
        self.pending_attachment = None
        self.file_cache_dir = os.path.join(tempfile.gettempdir(), "SecureChat")
        os.makedirs(self.file_cache_dir, exist_ok=True)
        self.receive_buffer = ""

        # ====================================================
        # SIGNALS
        # ====================================================

        self.signals = NetworkSignals()

        self.signals.message_received.connect(
            self.handle_server_message
        )

        self.signals.disconnected.connect(
            self.handle_disconnect
        )

        # ====================================================
        # GUI
        # ====================================================

        self.setup_ui()

        # ====================================================
        # CONNECT
        # ====================================================

        if self.sock is None:
            self.connect_to_server()
        else:
            # The authentication window already authenticated this exact
            # socket. Reuse it as the permanent chat connection.
            try:
                self.sock.settimeout(None)
            except Exception:
                pass
            print("Using authenticated chat connection.")
            threading.Thread(
                target=self.receive_messages,
                daemon=True
            ).start()
            self.my_id_label.setText(
                f"{self.account_username}  •  {self.account_id}"
            )

        # ====================================================
        # AUTO REFRESH USERS
        # ====================================================

        self.user_refresh_timer = QTimer(
            self
        )

        self.user_refresh_timer.timeout.connect(
            self.refresh_users
        )

        self.user_refresh_timer.start(
            3000
        )

    # ========================================================
    # GUI SETUP
    # ========================================================

    def setup_ui(self):

        central = QWidget()

        self.setCentralWidget(
            central
        )

        self.main_layout = QHBoxLayout(
            central
        )

        self.main_layout.setContentsMargins(
            8,
            8,
            8,
            8
        )

        self.main_layout.setSpacing(
            8
        )

        # ====================================================
        # SIDEBAR
        # ====================================================

        self.sidebar = QFrame()

        self.sidebar.setMinimumWidth(
            280
        )

        self.sidebar_layout = QVBoxLayout(
            self.sidebar
        )

        # ----------------------------------------------------
        # Header
        # ----------------------------------------------------

        header_layout = QHBoxLayout()

        self.title_label = QLabel(
            "SecureChat"
        )

        self.title_label.setStyleSheet(
            """
            QLabel {
                font-size: 25px;
                font-weight: bold;
            }
            """
        )

        header_layout.addWidget(
            self.title_label
        )

        header_layout.addStretch()

        # ----------------------------------------------------
        # Theme button
        # ----------------------------------------------------

        self.theme_button = QPushButton(
            "☾"
        )

        self.theme_button.setFixedSize(
            38,
            38
        )

        self.theme_button.clicked.connect(
            self.toggle_theme
        )

        header_layout.addWidget(
            self.theme_button
        )

        self.sidebar_layout.addLayout(
            header_layout
        )

        # ----------------------------------------------------
        # My profile
        # ----------------------------------------------------

        self.my_profile_frame = QFrame()

        profile_layout = QHBoxLayout(
            self.my_profile_frame
        )

        profile_layout.setContentsMargins(
            5,
            5,
            5,
            5
        )

        self.my_avatar = QLabel(
            "👤"
        )

        self.my_avatar.setFixedSize(
            42,
            42
        )

        self.my_avatar.setAlignment(
            Qt.AlignCenter
        )

        self.my_id_label = QLabel(
            "Connecting..."
        )

        profile_layout.addWidget(
            self.my_avatar
        )

        profile_layout.addWidget(
            self.my_id_label
        )

        profile_layout.addStretch()

        self.sidebar_layout.addWidget(
            self.my_profile_frame
        )

        # ----------------------------------------------------
        # Search
        # ----------------------------------------------------

        self.search_box = QLineEdit()

        self.search_box.setPlaceholderText(
            "🔍  Search..."
        )

        self.search_box.textChanged.connect(
            self.filter_users
        )

        self.sidebar_layout.addWidget(
            self.search_box
        )

        # ----------------------------------------------------
        # User list
        # ----------------------------------------------------

        self.user_list = QListWidget()

        self.user_list.itemClicked.connect(
            self.select_user
        )

        # Right click menu
        self.user_list.setContextMenuPolicy(
            Qt.CustomContextMenu
        )

        self.user_list.customContextMenuRequested.connect(
            self.show_contact_menu
        )

        self.sidebar_layout.addWidget(
            self.user_list
        )

        # ----------------------------------------------------
        # Refresh
        # ----------------------------------------------------

        self.refresh_button = QPushButton(
            "↻  Refresh Users"
        )

        self.refresh_button.clicked.connect(
            self.refresh_users
        )

        self.sidebar_layout.addWidget(
            self.refresh_button
        )

        # ====================================================
        # CHAT AREA
        # ====================================================

        self.chat_container = QFrame()

        chat_layout = QVBoxLayout(
            self.chat_container
        )

        chat_layout.setContentsMargins(
            0,
            0,
            0,
            0
        )

        chat_layout.setSpacing(
            0
        )

        # ====================================================
        # CHAT HEADER
        # ====================================================

        self.chat_header_frame = QFrame()

        header_layout = QHBoxLayout(
            self.chat_header_frame
        )

        self.chat_avatar = QLabel(
            "👤"
        )

        self.chat_avatar.setFixedSize(
            45,
            45
        )

        self.chat_avatar.setAlignment(
            Qt.AlignCenter
        )

        header_layout.addWidget(
            self.chat_avatar
        )

        header_text_layout = QVBoxLayout()

        self.chat_header = QLabel(
            "Select a user to start chatting"
        )

        self.chat_header.setStyleSheet(
            """
            QLabel {
                font-size: 18px;
                font-weight: bold;
            }
            """
        )

        self.status_label = QLabel(
            ""
        )

        self.status_label.setStyleSheet(
            """
            QLabel {
                font-size: 12px;
            }
            """
        )

        header_text_layout.addWidget(
            self.chat_header
        )

        header_text_layout.addWidget(
            self.status_label
        )

        header_layout.addLayout(
            header_text_layout
        )

        header_layout.addStretch()

        # Edit contact button
        self.edit_name_button = QPushButton(
            "✎"
        )

        self.edit_name_button.setFixedSize(
            38,
            38
        )

        self.edit_name_button.setToolTip(
            "Edit contact name"
        )

        self.edit_name_button.clicked.connect(
            self.edit_selected_contact
        )

        self.edit_name_button.setEnabled(
            False
        )

        header_layout.addWidget(
            self.edit_name_button
        )

        chat_layout.addWidget(
            self.chat_header_frame
        )

        # ====================================================
        # SCROLL AREA
        # ====================================================

        self.scroll_area = QScrollArea()

        self.scroll_area.setWidgetResizable(
            True
        )

        self.scroll_area.setFrameShape(
            QFrame.NoFrame
        )

        self.messages_widget = QWidget()

        self.messages_layout = QVBoxLayout(
            self.messages_widget
        )

        self.messages_layout.setContentsMargins(
            12,
            12,
            12,
            12
        )

        self.messages_layout.setSpacing(
            3
        )

        self.messages_layout.addStretch()

        self.scroll_area.setWidget(
            self.messages_widget
        )

        chat_layout.addWidget(
            self.scroll_area
        )

        # ====================================================
        # INPUT BAR
        # ====================================================

        self.input_frame = QFrame()

        input_layout = QHBoxLayout(
            self.input_frame
        )

        input_layout.setContentsMargins(
            8,
            8,
            8,
            8
        )

        # ----------------------------------------------------
        # Attachment button
        # ----------------------------------------------------

        self.attach_button = QPushButton(
            "📎"
        )

        self.attach_button.setFixedSize(
            40,
            40
        )

        self.attach_button.setToolTip(
            "Send files and images"
        )

        self.attach_button.clicked.connect(
            self.attachment_clicked
        )

        input_layout.addWidget(
            self.attach_button
        )

        # ----------------------------------------------------
        # Emoji button
        # ----------------------------------------------------

        self.emoji_button = QPushButton(
            "😊"
        )

        self.emoji_button.setFixedSize(
            40,
            40
        )

        self.emoji_button.setToolTip(
            "Emoji"
        )

        self.emoji_button.clicked.connect(
            self.emoji_clicked
        )

        input_layout.addWidget(
            self.emoji_button
        )

        # ----------------------------------------------------
        # Message input
        # ----------------------------------------------------

        self.message_input = MessageInput()
        self.message_input.image_pasted.connect(self.handle_pasted_image)

        self.message_input.setPlaceholderText(
            "Type a message..."
        )

        self.message_input.returnPressed.connect(
            self.send_message
        )

        input_layout.addWidget(
            self.message_input
        )

        # ----------------------------------------------------
        # Send
        # ----------------------------------------------------

        self.send_button = QPushButton(
            "Send"
        )

        self.send_button.setFixedWidth(
            80
        )

        self.send_button.clicked.connect(
            self.send_message
        )

        input_layout.addWidget(
            self.send_button
        )

        chat_layout.addWidget(
            self.input_frame
        )

        # ====================================================
        # MAIN LAYOUT
        # ====================================================

        self.main_layout.addWidget(
            self.sidebar,
            1
        )

        self.main_layout.addWidget(
            self.chat_container,
            3
        )

        # Apply theme
        self.apply_theme()

    # ========================================================
    # CONNECT TO SERVER
    # ========================================================

    def connect_to_server(self):

        try:

            self.sock = socket.socket(
                socket.AF_INET,
                socket.SOCK_STREAM
            )

            self.sock.connect(
                (
                    HOST,
                    PORT
                )
            )

            print(
                "Connected to server."
            )

            threading.Thread(
                target=self.receive_messages,
                daemon=True
            ).start()

        except Exception as e:

            self.my_id_label.setText(
                "Connection failed"
            )

            print(
                "Connection failed:",
                e
            )

    # ========================================================
    # RECEIVE
    # ========================================================

    def receive_messages(self):
        while self.running:
            try:
                data = self.sock.recv(65536)
                if not data:
                    break
                self.receive_buffer += data.decode("utf-8", errors="replace")
                while "\n" in self.receive_buffer:
                    line, self.receive_buffer = self.receive_buffer.split("\n", 1)
                    line = line.strip()
                    if line:
                        self.signals.message_received.emit(line)
            except Exception:
                break
        self.signals.disconnected.emit()

    # ========================================================
    # HANDLE SERVER MESSAGE
    # ========================================================

    def handle_server_message(
        self,
        message
    ):

        if message.startswith("FILE_ERROR:") or message.startswith("USER_OFFLINE:"):
            QMessageBox.warning(self, "Not delivered", message.split(":", 1)[1].strip())
            return

        if message.startswith("[FILE_SENT"):
            return

        if message.startswith("[FILE "):
            print("SERVER: [FILE message received]")
        else:
            print("SERVER:", repr(message))

        # ====================================================
        # TEMPORARY CONNECTION ID
        # ====================================================

        id_match = re.search(
            r"Your Client ID is:\s*(\d+)",
            message
        )

        if id_match:

            self.client_id = int(
                id_match.group(1)
            )

            # Authenticate immediately after the server gives us
            # the connection ID.
            if (
                self.account_username
                and self.account_password
                and not self.login_sent
            ):

                try:
                    self.sock.sendall(
                        f"/login {self.account_username} {self.account_password}\n".encode("utf-8")
                    )
                    self.login_sent = True
                except Exception as e:
                    print("Login send failed:", e)

            else:
                self.my_id_label.setText(
                    f"Connection: {self.client_id}"
                )
                self.refresh_users()

        # ====================================================
        # LOGIN SUCCESS
        # ====================================================

        login_match = re.search(
            r"LOGIN_SUCCESS:\s*Welcome\s+(.+?)\.\s*Account ID:\s*(SC\d+)",
            message,
            re.IGNORECASE
        )

        if login_match:

            self.authenticated = True
            self.account_username = login_match.group(1).strip()
            self.account_id = login_match.group(2).upper()

            self.my_id_label.setText(
                f"{self.account_username}  •  {self.account_id}"
            )

            self.refresh_users()

            return

        # ====================================================
        # LOGIN FAILURE
        # ====================================================

        if message.startswith("LOGIN_FAILED:"):
            self.authenticated = False
            return

        # ====================================================
        # USERS
        # ====================================================

        # Current server protocol: USERS|SC100001|Aman;SC100002|Pari
        # IMPORTANT: these messages must be routed to update_user_list().
        if message.startswith("USERS|") or "Connected users:" in message:
            self.update_user_list(message)
            return

        # ====================================================
        # PRIVATE MESSAGE
        # New format:
        # [PRIVATE from Rahul (SC100002)] Hello
        # ====================================================

        private_match = re.search(
            r"\[PRIVATE\s+from\s+(.+?)\s*\((SC\d+)\)\]\s*(.*)",
            message,
            re.DOTALL | re.IGNORECASE
        )

        if private_match:

            sender_name = private_match.group(1).strip()
            sender_id = private_match.group(2).upper()
            text = private_match.group(3).strip()

            self.contact_names[sender_id] = sender_name

            self.receive_private_message(
                sender_id,
                text
            )

            return

        # ====================================================
        # FILE MESSAGE - PHASE 3.5
        # [FILE from Rahul (SC100002)] photo.jpg|image/jpeg|BASE64
        # ====================================================
        file_match = re.search(
            r"\[FILE\s+from\s+(.+?)\s*\((SC\d+)\)\]\s*(.*?)\|(.*?)\|(.*)",
            message,
            re.IGNORECASE | re.DOTALL
        )
        if file_match:
            sender_id = file_match.group(2).upper()
            sender_name = file_match.group(1).strip()
            filename = file_match.group(3).strip()
            mime = file_match.group(4).strip()
            encoded = file_match.group(5).strip()
            self.contact_names.setdefault(sender_id, sender_name)
            self.receive_file_message(sender_id, filename, mime, encoded)
            return

        # ====================================================
        # OLD PRIVATE FORMAT - compatibility
        # ====================================================

        old_private = re.search(
            r"\[PRIVATE\s+from\s+(\d+)\]\s*(.*)",
            message,
            re.DOTALL
        )

        if old_private:

            sender_id = old_private.group(1)
            text = old_private.group(2).strip()

            self.receive_private_message(
                sender_id,
                text
            )

            return

        # Ignore our own send confirmation.
        if re.search(
            r"\[YOU\s*->",
            message
        ):
            return

        if (
            "joined the chat" in message
            or "left the chat" in message
        ):
            return

    # ========================================================
    # UPDATE USERS
    # ========================================================

    def update_user_list(self, message):
        old_selected = self.selected_user_id
        self.online_users.clear()

        # Phase 3.5 compact user-list protocol:
        # USERS|SC100001|Aman;SC100002|Rahul
        if message.startswith("USERS|"):
            body = message[6:]
            if body:
                for entry in body.split(";"):
                    parts = entry.split("|", 1)
                    if len(parts) != 2:
                        continue
                    account_id, username = parts[0].strip().upper(), parts[1].strip()
                    if not account_id or account_id == self.account_id:
                        continue
                    self.online_users.add(account_id)
                    self.known_users.add(account_id)
                    self.contact_names.setdefault(account_id, username)
                    self.conversations.setdefault(account_id, [])
                    self.unread_counts.setdefault(account_id, 0)
            self.rebuild_user_list(old_selected)
            print("ONLINE CONTACTS:", sorted(self.online_users))
            return

        # Compatibility with the previous Phase 3.3 server.
        pattern = re.compile(r"ID:\s*(\d+)\s*\|\s*Account ID:\s*(SC\d+)\s*\|\s*Username:\s*(.*?)\s*\|", re.IGNORECASE)
        for match in pattern.finditer(message):
            account_id = match.group(2).upper()
            username = match.group(3).strip()
            if account_id == "NOT_LOGGED_IN" or account_id == self.account_id:
                continue
            self.online_users.add(account_id)
            self.known_users.add(account_id)
            self.contact_names.setdefault(account_id, username)
            self.conversations.setdefault(account_id, [])
            self.unread_counts.setdefault(account_id, 0)

        self.rebuild_user_list(old_selected)

    # ========================================================
    # REBUILD CONTACT LIST
    # ========================================================

    def rebuild_user_list(
        self,
        selected_id=None
    ):

        self.user_list.clear()

        # Most recently active/chatty contacts first.
        user_ids = list(self.known_users)
        user_ids.sort(
            key=lambda uid: (
                uid not in self.online_users,
                -(len(self.conversations.get(uid, [])))
            )
        )

        for user_id in user_ids:

            item = QListWidgetItem()

            item.setData(
                Qt.UserRole,
                user_id
            )

            item.setSizeHint(
                QSize(0, 68)
            )

            name = self.get_contact_name(user_id)
            last_message = self.get_last_message(user_id)

            if len(last_message) > 32:
                last_message = last_message[:32] + "..."

            unread = self.unread_counts.get(user_id, 0)
            status = "online" if user_id in self.online_users else "offline"
            status_icon = "●" if user_id in self.online_users else "○"

            if unread > 0:
                badge = f"  🔴 +{unread}"
            else:
                badge = ""

            display_text = (
                f"{status_icon} {name}    {badge}\n"
                f"    {last_message}   · {status}"
            )

            item.setText(display_text)

            if user_id not in self.online_users:
                item.setForeground(QColor("#8a948f"))

            self.user_list.addItem(item)

        if selected_id is not None:
            for i in range(self.user_list.count()):
                item = self.user_list.item(i)
                if item.data(Qt.UserRole) == selected_id:
                    self.user_list.setCurrentItem(item)
                    break

    # ========================================================
    # GET CONTACT NAME
    # ========================================================

    def get_contact_name(
        self,
        user_id
    ):

        return self.contact_names.get(
            user_id,
            str(user_id)
        )

    # ========================================================
    # GET LAST MESSAGE
    # ========================================================

    def get_last_message(
        self,
        user_id
    ):

        conversation = self.conversations.get(
            user_id,
            []
        )

        if not conversation:

            return "No messages yet"

        last = conversation[-1]
        if last.get("kind") == "file":
            return ("🖼️ " if last.get("mime", "").startswith("image/") else "📎 ") + last.get("filename", "File")
        return last["text"]

    # ========================================================
    # REFRESH USERS
    # ========================================================

    def refresh_users(self):

        if self.sock is None:
            return

        if not self.running:
            return

        try:

            self.sock.sendall(
                b"/users\n"
            )

            print(
                "Requested users."
            )

        except Exception as e:

            print(
                "Refresh users failed:",
                e
            )

    # ========================================================
    # SELECT USER
    # ========================================================

    def select_user(
        self,
        item
    ):

        user_id = item.data(
            Qt.UserRole
        )

        if user_id is None:

            return

        self.selected_user_id = str(
            user_id
        )

        # ----------------------------------------------------
        # Clear unread
        # ----------------------------------------------------

        self.unread_users.discard(
            self.selected_user_id
        )

        self.unread_counts[
            self.selected_user_id
        ] = 0

        # ----------------------------------------------------
        # Header
        # ----------------------------------------------------

        self.update_chat_header()

        # ----------------------------------------------------
        # Enable edit button
        # ----------------------------------------------------

        self.edit_name_button.setEnabled(
            True
        )

        # ----------------------------------------------------
        # Clear displayed messages
        # ----------------------------------------------------

        self.clear_chat()

        # ----------------------------------------------------
        # Load conversation
        # ----------------------------------------------------

        conversation = self.conversations.get(
            self.selected_user_id,
            []
        )

        for message in conversation:

            # ------------------------------------------------
            # Restore file bubbles exactly like live incoming
            # files.  Previously every history item was rendered
            # as a normal MessageBubble, so an incoming file was
            # reduced to just its filename after the conversation
            # was reloaded/selected.
            # ------------------------------------------------
            if message.get("kind") == "file":
                self.display_file(
                    message.get("sender", ""),
                    message.get("filename", message.get("text", "File")),
                    int(message.get("size", 0) or 0),
                    message.get("path", ""),
                    message.get("mime", "application/octet-stream"),
                    message.get("time", datetime.now().strftime("%H:%M"))
                )
            else:
                self.display_message(
                    message["sender"],
                    message["text"],
                    message["time"]
                )

        # ----------------------------------------------------
        # Update sidebar
        # ----------------------------------------------------

        self.update_user_item(
            self.selected_user_id
        )

        self.message_input.setFocus()

    # ========================================================
    # UPDATE CHAT HEADER
    # ========================================================

    def update_chat_header(self):

        if self.selected_user_id is None:

            self.chat_header.setText(
                "Select a user to start chatting"
            )

            self.status_label.setText(
                ""
            )

            return

        user_id = self.selected_user_id

        name = self.get_contact_name(
            user_id
        )

        self.chat_header.setText(
            name
        )

        if user_id in self.online_users:

            self.status_label.setText(
                f"● online  •  ID: {user_id}"
            )

            self.status_label.setStyleSheet(
                """
                QLabel {
                    color: #0f9d73;
                    font-size: 12px;
                }
                """
            )

        else:

            self.status_label.setText(
                f"○ offline  •  ID: {user_id}"
            )

            self.status_label.setStyleSheet(
                """
                QLabel {
                    color: #888888;
                    font-size: 12px;
                }
                """
            )

    # ========================================================
    # SEND MESSAGE
    # ========================================================

    def send_message(self):
        if self.selected_user_id is None or self.sock is None:
            return

        if self.pending_attachment:
            path = self.pending_attachment
            self.pending_attachment = None
            self.message_input.clear()
            self.send_file(path)
            return

        text = self.message_input.text().strip()
        if not text:
            return
        try:
            self.sock.sendall(f"/msg {self.selected_user_id} {text}\n".encode("utf-8"))
            timestamp = datetime.now().strftime("%H:%M")
            self.known_users.add(self.selected_user_id)
            self.unread_counts.setdefault(self.selected_user_id, 0)
            self.conversations.setdefault(self.selected_user_id, []).append({"sender":"me", "text":text, "time":timestamp, "kind":"text"})
            self.display_message("me", text, timestamp)
            self.update_user_item(self.selected_user_id)
            self.message_input.clear()
        except Exception as e:
            print("Send failed:", e)

    # ========================================================
    # FILE / IMAGE SENDING - PHASE 3.5
    # ========================================================
    def attachment_clicked(self):
        if self.selected_user_id is None:
            QMessageBox.information(self, "Select a chat", "Select a user before sending a file.")
            return
        paths, _ = QFileDialog.getOpenFileNames(self, "Select files to send", "", "All Files (*)")
        for path in paths:
            self.send_file(path)

    def handle_pasted_image(self, path):
        if self.selected_user_id is None:
            QMessageBox.information(self, "Select a chat", "Select a user before pasting an image.")
            return
        self.pending_attachment = path
        self.message_input.setText("📷 Image ready — press Send")
        self.message_input.setFocus()

    def send_file(self, path):
        if not path or not os.path.isfile(path) or self.selected_user_id is None or self.sock is None:
            return
        try:
            size = os.path.getsize(path)
            if size > 10 * 1024 * 1024:
                QMessageBox.warning(self, "File too large", "Maximum file size is 10 MB in this demo phase.")
                return
            with open(path, "rb") as f:
                raw = f.read()
            encoded = base64.b64encode(raw).decode("ascii")
            # The server splits the command on spaces and the receiver splits on "|",
            # so neither may appear in the name that travels over the network.
            filename = re.sub(r"[\s|]+", "_", os.path.basename(path))[:180]
            mime = mimetypes.guess_type(filename)[0] or "application/octet-stream"
            command = f"/file {self.selected_user_id} {filename} {mime} {encoded}\n"
            self.sock.sendall(command.encode("utf-8"))

            timestamp = datetime.now().strftime("%H:%M")
            self.known_users.add(self.selected_user_id)
            self.unread_counts.setdefault(self.selected_user_id, 0)
            self.conversations.setdefault(self.selected_user_id, []).append({
                "sender": "me", "text": filename, "time": timestamp,
                "kind": "file", "filename": filename, "mime": mime,
                "path": path, "size": size
            })
            self.display_file("me", filename, size, path, mime, timestamp)
            self.update_user_item(self.selected_user_id)
        except Exception as e:
            QMessageBox.warning(self, "File send failed", str(e))
            print("File send failed:", e)

    def receive_file_message(self, sender_id, filename, mime, encoded):
        try:
            raw = base64.b64decode(encoded, validate=True)
            if len(raw) > 10 * 1024 * 1024:
                return
            safe_name = os.path.basename(filename)[:180]
            cache_path = os.path.join(self.file_cache_dir, f"{uuid.uuid4().hex}_{safe_name}")
            with open(cache_path, "wb") as f:
                f.write(raw)
            timestamp = datetime.now().strftime("%H:%M")
            sender_id = str(sender_id).upper()
            self.known_users.add(sender_id)
            self.unread_counts.setdefault(sender_id, 0)
            self.conversations.setdefault(sender_id, []).append({
                "sender": sender_id, "text": safe_name, "time": timestamp,
                "kind": "file", "filename": safe_name, "mime": mime,
                "path": cache_path, "size": len(raw)
            })
            if self.selected_user_id == sender_id:
                self.display_file(sender_id, safe_name, len(raw), cache_path, mime, timestamp)
            else:
                self.unread_counts[sender_id] += 1
                self.unread_users.add(sender_id)
                self.update_user_item(sender_id)
        except Exception as e:
            print("File receive failed:", e)

    # ========================================================
    # RECEIVE PRIVATE MESSAGE
    # ========================================================

    def receive_private_message(
        self,
        sender_id,
        text
    ):

        timestamp = datetime.now().strftime(
            "%H:%M"
        )

        # ----------------------------------------------------
        # Store
        # ----------------------------------------------------

        self.known_users.add(sender_id)
        sender_id = str(sender_id)

        self.conversations.setdefault(
            sender_id,
            []
        )
        self.unread_counts.setdefault(sender_id, 0)

        self.conversations[
            sender_id
        ].append(
            {
                "sender": str(sender_id),
                "text": text,
                "time": timestamp
            }
        )

        # ----------------------------------------------------
        # Current conversation
        # ----------------------------------------------------

        if self.selected_user_id == sender_id:

            self.display_message(
                str(sender_id),
                text,
                timestamp
            )

        # ----------------------------------------------------
        # Another conversation
        # ----------------------------------------------------

        else:

            self.unread_counts[sender_id] = (
                self.unread_counts.get(sender_id, 0) + 1
            )

            self.unread_users.add(sender_id)

            self.update_user_item(sender_id)

    # ========================================================
    # DISPLAY MESSAGE
    # ========================================================

    def display_message(self, sender, text, timestamp):
        bubble = MessageBubble(text, timestamp, sender == "me", self.dark_mode)
        self.messages_layout.insertWidget(self.messages_layout.count() - 1, bubble)
        QApplication.processEvents()
        self.scroll_area.verticalScrollBar().setValue(self.scroll_area.verticalScrollBar().maximum())

    def display_file(self, sender, filename, size, path, mime, timestamp):
        bubble = FileBubble(filename, size, path, mime, timestamp, sender == "me", self.dark_mode, self)
        self.messages_layout.insertWidget(self.messages_layout.count() - 1, bubble)
        QApplication.processEvents()
        self.scroll_area.verticalScrollBar().setValue(self.scroll_area.verticalScrollBar().maximum())

    # ========================================================
    # CLEAR CHAT
    # ========================================================

    def clear_chat(self):

        while (
            self.messages_layout.count() > 1
        ):

            item = self.messages_layout.takeAt(
                0
            )

            widget = item.widget()

            if widget:

                widget.deleteLater()

    # ========================================================
    # UPDATE USER ITEM
    # ========================================================

    def update_user_item(
        self,
        user_id
    ):

        # Rebuild the list so status, preview, time and unread badge
        # are always consistent.
        self.rebuild_user_list(self.selected_user_id)

    # ========================================================
    # EDIT CONTACT NAME
    # ========================================================

    def edit_selected_contact(self):

        if self.selected_user_id is None:

            return

        self.edit_contact_name(
            self.selected_user_id
        )

    # ========================================================
    # EDIT CONTACT NAME
    # ========================================================

    def edit_contact_name(
        self,
        user_id
    ):

        current_name = self.get_contact_name(
            user_id
        )

        new_name, ok = QInputDialog.getText(
            self,
            "Edit Contact Name",
            f"Name for Client {user_id}:",
            QLineEdit.Normal,
            current_name
        )

        if not ok:

            return

        new_name = new_name.strip()

        if not new_name:

            return

        # ----------------------------------------------------
        # IMPORTANT:
        #
        # This is stored ONLY inside this client.
        # It is NOT sent to the server.
        # ----------------------------------------------------

        self.contact_names[
            user_id
        ] = new_name

        # Update sidebar
        self.update_user_item(
            user_id
        )

        # Update header
        if self.selected_user_id == user_id:

            self.update_chat_header()

        print(
            f"Local contact name changed: "
            f"{user_id} -> {new_name}"
        )

    # ========================================================
    # RIGHT CLICK CONTACT MENU
    # ========================================================

    def show_contact_menu(
        self,
        position
    ):

        item = self.user_list.itemAt(
            position
        )

        if item is None:

            return

        user_id = item.data(
            Qt.UserRole
        )

        menu = QMenu(
            self
        )

        edit_action = menu.addAction(
            "✎ Edit contact name"
        )

        reset_action = menu.addAction(
            "↩ Reset contact name"
        )

        action = menu.exec(
            self.user_list.mapToGlobal(
                position
            )
        )

        if action == edit_action:

            self.edit_contact_name(
                user_id
            )

        elif action == reset_action:

            self.contact_names.pop(
                user_id,
                None
            )

            self.update_user_item(
                user_id
            )

            if self.selected_user_id == user_id:

                self.update_chat_header()

    # ========================================================
    # SEARCH
    # ========================================================

    def filter_users(
        self,
        search_text
    ):

        search_text = (
            search_text
            .strip()
            .lower()
        )

        for i in range(
            self.user_list.count()
        ):

            item = self.user_list.item(i)

            user_id = item.data(
                Qt.UserRole
            )

            name = self.get_contact_name(
                user_id
            ).lower()

            id_text = str(
                user_id
            )

            item.setHidden(
                search_text not in name
                and search_text not in id_text
            )

    # ========================================================
    # EMOJI PICKER - PHASE 3.5
    # ========================================================
    def emoji_clicked(self):
        picker = EmojiPicker(self, self.dark_mode)
        picker.chosen.connect(self.insert_emoji)
        picker.adjustSize()
        pos = self.emoji_button.mapToGlobal(self.emoji_button.rect().topLeft())
        picker.move(pos.x(), pos.y() - picker.height() - 10)
        picker.show()
        self._picker = picker

    def insert_emoji(self, emoji):
        if self.pending_attachment:
            self.pending_attachment = None
            self.message_input.clear()
        self.message_input.insert(emoji)
        self.message_input.setFocus()


    # ========================================================
    # TOGGLE DARK MODE
    # ========================================================

    def toggle_theme(self):

        self.dark_mode = not self.dark_mode

        self.apply_theme()

        # Rebuild current conversation
        if self.selected_user_id is not None:

            conversation = self.conversations.get(
                self.selected_user_id,
                []
            )

            self.clear_chat()

            for message in conversation:

                self.display_message(
                    message["sender"],
                    message["text"],
                    message["time"]
                )

    # ========================================================
    # APPLY THEME
    # ========================================================

    def style_icons(self):
        """Round avatar badges and emoji-capable fonts for the small icon buttons."""
        if self.dark_mode:
            avatar = "QLabel { background: #123d3b; border-radius: 21px; color: #e6eeee; }"
        else:
            avatar = "QLabel { background: #dff1ee; border-radius: 21px; color: #0b4f4a; }"
        for name in ("my_avatar", "chat_avatar"):
            w = getattr(self, name, None)
            if w is not None:
                w.setFont(emoji_font(13))
                w.setStyleSheet(avatar)
        for name in ("attach_button", "emoji_button", "theme_button", "edit_name_button"):
            w = getattr(self, name, None)
            if w is not None:
                w.setFont(emoji_font(13))

    def apply_theme(self):
        if self.dark_mode:
            self.setStyleSheet(
                """
                QMainWindow { background-color: #0c1316; font-family: "Segoe UI", "Inter", "Helvetica Neue", Arial, "Segoe UI Emoji", "Apple Color Emoji", "Noto Color Emoji", sans-serif; }
                QFrame { background-color: #121c20; color: #e6eeee; }
                QLabel { color: #e6eeee; background: transparent; }
                QListWidget {
                    background-color: #0f181c; color: #e6eeee;
                    border: 1px solid #223138; border-radius: 12px; outline: none; padding: 4px;
                }
                QListWidget::item { padding: 11px 12px; border-radius: 9px; margin: 2px 2px; }
                QListWidget::item:hover { background-color: #172429; }
                QListWidget::item:selected { background-color: #123d3b; color: #ffffff; }
                QLineEdit {
                    background-color: #0f181c; color: #e6eeee;
                    border: 1px solid #2a3b43; border-radius: 12px; padding: 10px 14px; font-size: 14px;
                    selection-background-color: #0f766e;
                }
                QLineEdit:focus { border: 1px solid #2aa79b; }
                QPushButton {
                    background-color: #172429; color: #e6eeee;
                    border: 1px solid #2a3b43; border-radius: 12px; padding: 9px 14px;
                }
                QPushButton:hover { background-color: #1f3239; border-color: #2aa79b; }
                QPushButton:pressed { background-color: #0f766e; }
                QScrollArea { background-color: #0c1316; border: none; }
                QScrollArea > QWidget > QWidget { background-color: #0c1316; }
                QScrollArea QFrame { background: transparent; border: none; }
                
                QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
                QScrollBar::handle:vertical { background: #2a3b43; border-radius: 4px; min-height: 30px; }
                QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
                QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }

                """
            )
            self.theme_button.setText("☀")
            self.style_icons()
        else:
            self.setStyleSheet(
                """
                QMainWindow { background-color: #f1eee6; font-family: "Segoe UI", "Inter", "Helvetica Neue", Arial, "Segoe UI Emoji", "Apple Color Emoji", "Noto Color Emoji", sans-serif; }
                QFrame { background-color: #faf8f3; color: #1d2b2e; }
                QLabel { color: #1d2b2e; background: transparent; }
                QListWidget {
                    background-color: #ffffff; color: #1d2b2e;
                    border: 1px solid #e6e1d6; border-radius: 12px; outline: none; padding: 4px;
                }
                QListWidget::item { padding: 11px 12px; border-radius: 9px; margin: 2px 2px; }
                QListWidget::item:hover { background-color: #f4f1ea; }
                QListWidget::item:selected { background-color: #dff1ee; color: #0b4f4a; }
                QLineEdit {
                    background-color: #ffffff; color: #1d2b2e;
                    border: 1px solid #ddd7c9; border-radius: 12px; padding: 10px 14px; font-size: 14px;
                    selection-background-color: #bfe3de;
                }
                QLineEdit:focus { border: 1px solid #0f766e; }
                QPushButton {
                    background-color: #ffffff; color: #1d2b2e;
                    border: 1px solid #ddd7c9; border-radius: 12px; padding: 9px 14px;
                }
                QPushButton:hover { background-color: #eef7f5; border-color: #0f766e; color: #0b4f4a; }
                QPushButton:pressed { background-color: #dff1ee; }
                QScrollArea { background-color: #f1eee6; border: none; }
                QScrollArea > QWidget > QWidget { background-color: #f1eee6; }
                QScrollArea QFrame { background: transparent; border: none; }
                
                QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
                QScrollBar::handle:vertical { background: #cfc8b8; border-radius: 4px; min-height: 30px; }
                QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
                QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }

                """
            )
            self.theme_button.setText("☾")
            self.style_icons()

    # ========================================================
    # DISCONNECT
    # ========================================================

    def handle_disconnect(self):

        self.my_id_label.setText(
            "My ID: Disconnected"
        )

        self.online_users.clear()

        if hasattr(self, "user_refresh_timer"):
            self.user_refresh_timer.stop()

        # IMPORTANT: do NOT clear known_users or conversations here.
        # If the other user is still connected, their chat must remain
        # visible and simply become offline.
        self.rebuild_user_list(self.selected_user_id)
        self.update_chat_header()

        print(
            "Disconnected from server. Chats kept for this session."
        )

    # ========================================================
    # CLOSE WINDOW
    # ========================================================

    def closeEvent(
        self,
        event
    ):

        self.running = False

        if hasattr(
            self,
            "user_refresh_timer"
        ):

            self.user_refresh_timer.stop()

        try:

            if self.sock:

                self.sock.sendall(
                    b"/quit\n"
                )

                self.sock.shutdown(
                    socket.SHUT_RDWR
                )

                self.sock.close()

        except Exception:

            pass

        event.accept()


# ============================================================
# AUTHENTICATION WINDOW - PHASE 3.4
# ============================================================

class AuthSignals(QObject):

    finished = Signal(bool, str, str, str)


class AuthWindow(QMainWindow):

    def __init__(self):

        super().__init__()

        self.setWindowTitle("SecureChat - Login")
        self.setFixedSize(430, 560)

        self.auth_sock = None
        self.auth_running = False
        self.auth_signals = AuthSignals()
        self.auth_signals.finished.connect(self.auth_finished)

        self.setup_auth_ui()
        self.apply_auth_theme()

    def setup_auth_ui(self):

        central = QWidget()
        self.setCentralWidget(central)

        layout = QVBoxLayout(central)
        layout.setContentsMargins(45, 35, 45, 35)
        layout.setSpacing(14)

        title = QLabel("SecureChat")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 32px; font-weight: 700; color: #0f766e; letter-spacing: 0.5px;")
        layout.addWidget(title)

        subtitle = QLabel("Secure private messaging")
        subtitle.setAlignment(Qt.AlignCenter)
        layout.addWidget(subtitle)

        layout.addSpacing(15)

        self.mode_label = QLabel("Login to your account")
        self.mode_label.setAlignment(Qt.AlignCenter)
        self.mode_label.setStyleSheet("font-size: 18px; font-weight: bold;")
        layout.addWidget(self.mode_label)

        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("Username")
        layout.addWidget(self.username_input)

        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Password")
        self.password_input.setEchoMode(QLineEdit.Password)
        layout.addWidget(self.password_input)

        self.action_button = QPushButton("Login")
        self.action_button.setMinimumHeight(42)
        self.action_button.clicked.connect(self.perform_action)
        layout.addWidget(self.action_button)

        self.switch_button = QPushButton("Create a new account")
        self.switch_button.setFlat(True)
        self.switch_button.clicked.connect(self.toggle_mode)
        layout.addWidget(self.switch_button)

        self.status_label = QLabel("")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        layout.addStretch()

        info = QLabel("Your account ID is permanent and is used\nto identify you on SecureChat.")
        info.setAlignment(Qt.AlignCenter)
        info.setStyleSheet("color: #7f8a88; font-size: 11px;")
        layout.addWidget(info)

        self.register_mode = False

    def apply_auth_theme(self):
        self.setStyleSheet("""
            QMainWindow { background-color: #f1eee6; font-family: "Segoe UI", "Inter", "Helvetica Neue", Arial, "Segoe UI Emoji", "Apple Color Emoji", "Noto Color Emoji", sans-serif; }
            QLabel { color: #1d2b2e; }
            QLineEdit {
                background: #ffffff;
                border: 1px solid #ddd7c9;
                border-radius: 12px;
                padding: 12px 14px;
                font-size: 14px;
                selection-background-color: #bfe3de;
            }
            QLineEdit:focus { border: 1px solid #0f766e; }
            QPushButton {
                background: #0f766e;
                color: white;
                border: none;
                border-radius: 12px;
                padding: 12px;
                font-size: 14px;
                font-weight: 600;
            }
            QPushButton:hover { background: #0b5f59; }
            QPushButton:flat {
                background: transparent;
                color: #0b5f59;
            }
        """)

    def toggle_mode(self):

        self.register_mode = not self.register_mode

        if self.register_mode:
            self.mode_label.setText("Create your account")
            self.action_button.setText("Register")
            self.switch_button.setText("Already have an account? Login")
        else:
            self.mode_label.setText("Login to your account")
            self.action_button.setText("Login")
            self.switch_button.setText("Create a new account")

        self.status_label.clear()

    def perform_action(self):

        username = self.username_input.text().strip()
        password = self.password_input.text()

        if not username or not password:
            self.status_label.setText("Please enter username and password.")
            return

        self.action_button.setEnabled(False)
        self.switch_button.setEnabled(False)
        self.status_label.setText("Connecting to server...")

        command = (
            f"/register {username} {password}"
            if self.register_mode
            else f"/login {username} {password}"
        )

        threading.Thread(
            target=self.auth_worker,
            args=(command,),
            daemon=True
        ).start()

    def auth_worker(self, command):

        sock = None

        try:

            sock = socket.socket(
                socket.AF_INET,
                socket.SOCK_STREAM
            )

            sock.settimeout(8)
            sock.connect((HOST, PORT))

            # Server sends the temporary client ID first.
            initial = sock.recv(4096).decode(
                "utf-8",
                errors="replace"
            )

            sock.sendall(
                (command + "\n").encode("utf-8")
            )

            response = ""

            for _ in range(4):

                data = sock.recv(4096)

                if not data:
                    break

                response += data.decode(
                    "utf-8",
                    errors="replace"
                )

                if (
                    "REGISTRATION_SUCCESS:" in response
                    or "REGISTRATION_ERROR:" in response
                    or "LOGIN_SUCCESS:" in response
                    or "LOGIN_FAILED:" in response
                ):
                    break

            if "REGISTRATION_SUCCESS:" in response:
                sock.close()

                match = re.search(
                    r"Account ID:\s*(SC\d+)",
                    response,
                    re.IGNORECASE
                )

                account_id = match.group(1).upper() if match else ""

                self.auth_signals.finished.emit(
                    True,
                    "registered",
                    response.strip(),
                    account_id
                )

                return

            if "LOGIN_SUCCESS:" in response:

                match = re.search(
                    r"Account ID:\s*(SC\d+)",
                    response,
                    re.IGNORECASE
                )

                account_id = match.group(1).upper() if match else ""

                # Keep this authenticated socket alive and hand it to
                # ChatWindow. This avoids a second login on another socket.
                try:
                    sock.settimeout(None)
                except Exception:
                    pass
                self.auth_sock = sock

                self.auth_signals.finished.emit(
                    True,
                    "login",
                    response.strip(),
                    account_id
                )

                return

            self.auth_signals.finished.emit(
                False,
                "error",
                response.strip() or "No response from server.",
                ""
            )

        except Exception as e:

            if sock:
                try:
                    sock.close()
                except Exception:
                    pass

            self.auth_signals.finished.emit(
                False,
                "error",
                f"Connection failed: {e}",
                ""
            )

    def auth_finished(self, success, action, message, account_id):

        self.action_button.setEnabled(True)
        self.switch_button.setEnabled(True)

        if not success:
            self.status_label.setText(message)
            return

        if action == "registered":

            self.status_label.setText(
                f"{message}\n\nAccount ID: {account_id}\n\nYou can now login."
            )

            self.register_mode = False
            self.mode_label.setText("Login to your account")
            self.action_button.setText("Login")
            self.switch_button.setText("Create a new account")

            self.password_input.clear()
            self.password_input.setFocus()

            return

        # Login succeeded. Open the real chat window.
        username = self.username_input.text().strip()
        password = self.password_input.text()

        chat_sock = self.auth_sock
        self.auth_sock = None

        self.chat_window = ChatWindow(
            username=username,
            password=password,
            account_id=account_id,
            existing_socket=chat_sock
        )

        self.chat_window.show()
        self.close()


# ============================================================
# APPLICATION START
# ============================================================

if __name__ == "__main__":

    app = QApplication(
        sys.argv
    )

    window = AuthWindow()

    window.show()

    sys.exit(
        app.exec()
    )