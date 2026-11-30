import sys
import socket
import threading
import re
from datetime import datetime

from PySide6.QtCore import Qt, Signal, QObject, QTimer, QSize
from PySide6.QtGui import QColor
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
)


# ============================================================
# SERVER SETTINGS
# ============================================================

HOST = "127.0.0.1"
PORT = 8080


# ============================================================
# COLORS
# ============================================================

LIGHT_BLUE = "#0b93f6"
DARK_BLUE = "#087fd1"


# ============================================================
# NETWORK SIGNALS
# ============================================================

class NetworkSignals(QObject):

    message_received = Signal(str)
    disconnected = Signal()


# ============================================================
# MESSAGE BUBBLE
# ============================================================

class MessageBubble(QFrame):

    def __init__(
        self,
        text,
        timestamp,
        is_me=False,
        dark_mode=False
    ):

        super().__init__()

        layout = QHBoxLayout(self)

        layout.setContentsMargins(
            8,
            3,
            8,
            3
        )

        # ----------------------------------------------------
        # Message container
        # ----------------------------------------------------

        bubble_layout = QVBoxLayout()

        bubble_layout.setContentsMargins(
            0,
            0,
            0,
            0
        )

        bubble_layout.setSpacing(2)

        # ----------------------------------------------------
        # Message text
        # ----------------------------------------------------

        message_label = QLabel(
            text
        )

        message_label.setWordWrap(
            True
        )

        message_label.setTextInteractionFlags(
            Qt.TextSelectableByMouse
        )

        message_label.setMaximumWidth(
            500
        )

        # ----------------------------------------------------
        # Timestamp
        # ----------------------------------------------------

        time_label = QLabel(
            timestamp
        )

        time_label.setAlignment(
            Qt.AlignRight
        )

        # ----------------------------------------------------
        # MY MESSAGE
        # ----------------------------------------------------

        if is_me:

            message_label.setStyleSheet(
                """
                QLabel {
                    background-color: #0b93f6;
                    color: white;
                    border-radius: 13px;
                    padding: 9px 13px;
                    font-size: 14px;
                }
                """
            )

            time_label.setStyleSheet(
                """
                QLabel {
                    color: #e8f5ff;
                    font-size: 10px;
                    background: transparent;
                    padding: 0px;
                }
                """
            )

            bubble_layout.addWidget(
                message_label
            )

            bubble_layout.addWidget(
                time_label
            )

            layout.addStretch()

            layout.addLayout(
                bubble_layout
            )

        # ----------------------------------------------------
        # OTHER USER MESSAGE
        # ----------------------------------------------------

        else:

            if dark_mode:

                message_label.setStyleSheet(
                    """
                    QLabel {
                        background-color: #2d2d2d;
                        color: #eeeeee;
                        border: 1px solid #444444;
                        border-radius: 13px;
                        padding: 9px 13px;
                        font-size: 14px;
                    }
                    """
                )

                time_label.setStyleSheet(
                    """
                    QLabel {
                        color: #999999;
                        font-size: 10px;
                        background: transparent;
                        padding: 0px;
                    }
                    """
                )

            else:

                message_label.setStyleSheet(
                    """
                    QLabel {
                        background-color: white;
                        color: #222222;
                        border: 1px solid #dddddd;
                        border-radius: 13px;
                        padding: 9px 13px;
                        font-size: 14px;
                    }
                    """
                )

                time_label.setStyleSheet(
                    """
                    QLabel {
                        color: #888888;
                        font-size: 10px;
                        background: transparent;
                        padding: 0px;
                    }
                    """
                )

            bubble_layout.addWidget(
                message_label
            )

            bubble_layout.addWidget(
                time_label
            )

            layout.addLayout(
                bubble_layout
            )

            layout.addStretch()


# ============================================================
# MAIN WINDOW
# ============================================================

class ChatWindow(QMainWindow):

    def __init__(self, username=None, password=None, account_id=None):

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

        self.sock = None

        self.running = True

        self.client_id = None

        # Logged-in account information
        self.account_username = username
        self.account_password = password
        self.account_id = account_id
        self.login_sent = False
        self.authenticated = False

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

        self.connect_to_server()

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
            "Attachments — coming later"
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
            "Emoji — coming later"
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

        self.message_input = QLineEdit()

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

                data = self.sock.recv(
                    4096
                )

                if not data:
                    break

                message = data.decode(
                    "utf-8",
                    errors="replace"
                )

                print(
                    "RECEIVED:",
                    repr(message)
                )

                self.signals.message_received.emit(
                    message
                )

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

        print(
            "SERVER:",
            repr(message)
        )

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

        if "Connected users:" in message:

            self.update_user_list(
                message
            )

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

    def update_user_list(
        self,
        message
    ):

        old_selected = self.selected_user_id

        self.online_users.clear()

        # New Phase 3.3 format:
        # ID: 1002 | Account ID: SC100002 | Username: Rahul | Address: ...
        pattern = re.compile(
            r"ID:\s*(\d+)\s*\|\s*Account ID:\s*(SC\d+)\s*\|\s*Username:\s*(.*?)\s*\|",
            re.IGNORECASE
        )

        for match in pattern.finditer(message):

            connection_id = int(match.group(1))
            account_id = match.group(2).upper()
            username = match.group(3).strip()

            if account_id == "NOT_LOGGED_IN":
                continue

            if (
                self.account_id
                and account_id == self.account_id
            ):
                continue

            self.online_users.add(account_id)
            self.known_users.add(account_id)
            self.contact_names[account_id] = username
            self.conversations.setdefault(account_id, [])
            self.unread_counts.setdefault(account_id, 0)

        # Compatibility with old server output.
        if not pattern.search(message):

            old_matches = re.findall(
                r"\bID:\s*(\d+)\b",
                message
            )

            for user_id in old_matches:

                try:
                    user_id = int(user_id)
                except ValueError:
                    continue

                if user_id == self.client_id:
                    continue

                key = str(user_id)
                self.online_users.add(key)
                self.known_users.add(key)
                self.conversations.setdefault(key, [])
                self.unread_counts.setdefault(key, 0)

        self.rebuild_user_list(old_selected)

        print(
            "ONLINE USERS:",
            sorted(self.online_users)
        )
        print(
            "KNOWN USERS:",
            sorted(self.known_users)
        )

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
                item.setForeground(QColor("#888888"))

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

        return conversation[-1]["text"]

    # ========================================================
    # REFRESH USERS
    # ========================================================

    def refresh_users(self):

        if self.sock is None:
            return

        if not self.running:
            return

        try:

            self.sock.send(
                b"/users"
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
                    color: #20a050;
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

        text = (
            self.message_input
            .text()
            .strip()
        )

        if not text:

            return

        if self.selected_user_id is None:

            return

        if self.sock is None:

            return

        try:

            # ------------------------------------------------
            # Send to server
            # ------------------------------------------------

            command = (
                f"/msg {self.selected_user_id} {text}\n"
            )

            self.sock.sendall(
                command.encode(
                    "utf-8"
                )
            )

            # ------------------------------------------------
            # Timestamp
            # ------------------------------------------------

            timestamp = datetime.now().strftime(
                "%H:%M"
            )

            # ------------------------------------------------
            # Store
            # ------------------------------------------------

            self.known_users.add(self.selected_user_id)
            self.unread_counts.setdefault(self.selected_user_id, 0)
            self.conversations.setdefault(
                self.selected_user_id,
                []
            )

            self.conversations[
                self.selected_user_id
            ].append(
                {
                    "sender": "me",
                    "text": text,
                    "time": timestamp
                }
            )

            # ------------------------------------------------
            # Display
            # ------------------------------------------------

            self.display_message(
                "me",
                text,
                timestamp
            )

            # ------------------------------------------------
            # Update sidebar
            # ------------------------------------------------

            self.update_user_item(
                self.selected_user_id
            )

            self.message_input.clear()

        except Exception as e:

            print(
                "Send failed:",
                e
            )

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

    def display_message(
        self,
        sender,
        text,
        timestamp
    ):

        bubble = MessageBubble(
            text,
            timestamp,
            sender == "me",
            self.dark_mode
        )

        self.messages_layout.insertWidget(
            self.messages_layout.count() - 1,
            bubble
        )

        QApplication.processEvents()

        scrollbar = (
            self.scroll_area.verticalScrollBar()
        )

        scrollbar.setValue(
            scrollbar.maximum()
        )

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
    # ATTACHMENT BUTTON
    # ========================================================

    def attachment_clicked(self):

        QMessageBox.information(
            self,
            "Attachments",
            "File transfer will be implemented "
            "in a later phase."
        )

    # ========================================================
    # EMOJI BUTTON
    # ========================================================

    def emoji_clicked(self):

        QMessageBox.information(
            self,
            "Emoji",
            "Emoji picker will be implemented "
            "in a later UI phase."
        )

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

    def apply_theme(self):

        if self.dark_mode:

            self.setStyleSheet(
                """
                QMainWindow {
                    background-color: #111827;
                }

                QFrame {
                    background-color: #172033;
                    color: #f3f4f6;
                }

                QLabel {
                    color: #f3f4f6;
                }

                QListWidget {
                    background-color: #141c2b;
                    color: #f3f4f6;
                    border: 1px solid #293548;
                    border-radius: 10px;
                    outline: none;
                }

                QListWidget::item {
                    padding: 8px 10px;
                    border-bottom: 1px solid #202b3d;
                }

                QListWidget::item:hover {
                    background-color: #1d2a3d;
                }

                QListWidget::item:selected {
                    background-color: #24344b;
                    color: #ffffff;
                    border-left: 3px solid #60a5fa;
                }

                QLineEdit {
                    background-color: #1a2536;
                    color: #f3f4f6;
                    border: 1px solid #334155;
                    border-radius: 9px;
                    padding: 9px;
                }

                QPushButton {
                    background-color: #1b283b;
                    color: #f3f4f6;
                    border: 1px solid #334155;
                    border-radius: 9px;
                    padding: 8px;
                }

                QPushButton:hover {
                    background-color: #26364c;
                }

                QScrollArea {
                    background-color: #172033;
                    border: none;
                }
                """
            )

            self.theme_button.setText("☀")

        else:


            self.setStyleSheet(
                """
                QMainWindow {
                    background-color: #f2f2f2;
                }

                QFrame {
                    background-color: #f7f7f7;
                    color: #222222;
                }

                QLabel {
                    color: #222222;
                }

                QListWidget {
                    background-color: white;
                    color: #222222;
                    border: 1px solid #dddddd;
                    border-radius: 6px;
                }

                QListWidget::item {
                    padding: 10px;
                    border-bottom: 1px solid #eeeeee;
                }

                QListWidget::item:selected {
                    background-color: #e4f2ff;
                    color: black;
                }

                QLineEdit {
                    background-color: white;
                    color: #222222;
                    border: 1px solid #cccccc;
                    border-radius: 6px;
                    padding: 8px;
                }

                QPushButton {
                    background-color: white;
                    color: #222222;
                    border: 1px solid #cccccc;
                    border-radius: 6px;
                    padding: 7px;
                }

                QPushButton:hover {
                    background-color: #eeeeee;
                }

                QScrollArea {
                    background-color: #eeeeee;
                }
                """
            )

            self.theme_button.setText(
                "☾"
            )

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

                self.sock.send(
                    b"/quit"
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
        title.setStyleSheet("font-size: 30px; font-weight: bold;")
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
        info.setStyleSheet("color: #777777; font-size: 11px;")
        layout.addWidget(info)

        self.register_mode = False

    def apply_auth_theme(self):

        self.setStyleSheet("""
            QMainWindow { background-color: #f4f6f8; }
            QLabel { color: #202124; }
            QLineEdit {
                background: white;
                border: 1px solid #d5d9df;
                border-radius: 9px;
                padding: 11px;
                font-size: 14px;
            }
            QPushButton {
                background: #0b93f6;
                color: white;
                border: none;
                border-radius: 9px;
                padding: 10px;
                font-size: 14px;
            }
            QPushButton:hover { background: #087fd1; }
            QPushButton:flat {
                background: transparent;
                color: #087fd1;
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

            sock.close()

            if "REGISTRATION_SUCCESS:" in response:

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

        self.chat_window = ChatWindow(
            username=username,
            password=password,
            account_id=account_id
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