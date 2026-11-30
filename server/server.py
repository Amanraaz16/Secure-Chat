import socket
import threading
import re
import hashlib
import os
import hmac


# ============================================================
# SERVER SETTINGS
# ============================================================

HOST = "0.0.0.0"
PORT = 8080
BUFFER_SIZE = 4096


# ============================================================
# CONNECTED CLIENTS
# ============================================================

clients = {}
clients_lock = threading.Lock()


# ============================================================
# REGISTERED ACCOUNTS
#
# Phase 3.3:
# Accounts are still stored in RAM.
# Permanent database storage comes in Phase 4.
# ============================================================

accounts = {}
accounts_lock = threading.Lock()


# ============================================================
# TEMPORARY CONNECTION IDs
#
# These belong to the current socket connection only.
#
# Example:
# Connection 1 -> 1001
# Connection 2 -> 1002
#
# They are NOT permanent account IDs.
# ============================================================

next_client_id = 1001
client_id_lock = threading.Lock()


# ============================================================
# PERMANENT ACCOUNT IDs
#
# Example:
#
# Aman  -> SC100001
# Rahul -> SC100002
# ============================================================

next_account_id = 100001
account_id_lock = threading.Lock()


# ============================================================
# GENERATE TEMPORARY CONNECTION ID
# ============================================================

def generate_client_id():
    global next_client_id

    with client_id_lock:
        client_id = next_client_id
        next_client_id += 1
        return client_id


# ============================================================
# GENERATE PERMANENT ACCOUNT ID
# ============================================================

def generate_account_id():
    global next_account_id

    with account_id_lock:
        account_id = f"SC{next_account_id:06d}"
        next_account_id += 1
        return account_id


# ============================================================
# PASSWORD HASHING
# ============================================================

def hash_password(password, salt=None):
    if salt is None:
        salt = os.urandom(16)

    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        200_000
    )

    return salt.hex(), password_hash.hex()


# ============================================================
# VERIFY PASSWORD
# ============================================================

def verify_password(password, salt_hex, stored_hash_hex):
    try:
        salt = bytes.fromhex(salt_hex)

        _, calculated_hash = hash_password(
            password,
            salt
        )

        return hmac.compare_digest(
            calculated_hash,
            stored_hash_hex
        )

    except (ValueError, TypeError):
        return False


# ============================================================
# VALIDATION
# ============================================================

def valid_username(username):
    return re.fullmatch(
        r"[A-Za-z0-9_]{3,20}",
        username
    ) is not None


def valid_password(password):
    return 6 <= len(password) <= 72


# ============================================================
# SEND TEXT
# ============================================================

def send_text(client_socket, text):
    try:
        client_socket.sendall(
            text.encode("utf-8")
        )
        return True

    except (
        ConnectionResetError,
        BrokenPipeError,
        OSError
    ):
        return False


# ============================================================
# REGISTER ACCOUNT
# ============================================================

def register_account(client_socket, username, password):

    username = username.strip()

    # --------------------------------------------------------
    # Validate username
    # --------------------------------------------------------

    if not valid_username(username):
        send_text(
            client_socket,
            "REGISTRATION_ERROR: "
            "Username must be 3-20 characters and use "
            "only letters, numbers, or _.\n"
        )
        return

    # --------------------------------------------------------
    # Validate password
    # --------------------------------------------------------

    if not valid_password(password):
        send_text(
            client_socket,
            "REGISTRATION_ERROR: "
            "Password must be between 6 and 72 characters.\n"
        )
        return

    username_key = username.lower()

    # --------------------------------------------------------
    # Create account
    # --------------------------------------------------------

    with accounts_lock:

        # Duplicate username check
        if username_key in accounts:

            send_text(
                client_socket,
                "REGISTRATION_ERROR: "
                "Username already exists.\n"
            )
            return

        # Generate permanent account ID
        account_id = generate_account_id()

        # Hash password
        salt, password_hash = hash_password(password)

        # Store account
        accounts[username_key] = {
            "account_id": account_id,
            "username": username,
            "salt": salt,
            "password_hash": password_hash,
        }

    # --------------------------------------------------------
    # Registration success
    # --------------------------------------------------------

    send_text(
        client_socket,
        f"REGISTRATION_SUCCESS: "
        f"Account created for {username}. "
        f"Account ID: {account_id}\n"
    )

    print(
        f"[ACCOUNT] Registered: "
        f"{username} ({account_id})"
    )


# ============================================================
# LOGIN ACCOUNT
# ============================================================

def login_account(client_id, client_socket, username, password):

    username = username.strip()
    username_key = username.lower()

    # --------------------------------------------------------
    # Find account
    # --------------------------------------------------------

    with accounts_lock:
        account = accounts.get(username_key)

    # --------------------------------------------------------
    # Do not reveal whether username exists
    # --------------------------------------------------------

    if account is None:

        send_text(
            client_socket,
            "LOGIN_FAILED: "
            "Invalid username or password.\n"
        )

        return

    # --------------------------------------------------------
    # Verify password
    # --------------------------------------------------------

    if not verify_password(
        password,
        account["salt"],
        account["password_hash"]
    ):

        send_text(
            client_socket,
            "LOGIN_FAILED: "
            "Invalid username or password.\n"
        )

        return

    # --------------------------------------------------------
    # Attach account to current connection
    # --------------------------------------------------------

    with clients_lock:

        client_info = clients.get(client_id)

        if client_info is None:
            return

        client_info["account_id"] = account["account_id"]
        client_info["username"] = account["username"]
        client_info["logged_in"] = True

    # --------------------------------------------------------
    # Login success
    # --------------------------------------------------------

    send_text(
        client_socket,
        f"LOGIN_SUCCESS: "
        f"Welcome {account['username']}. "
        f"Account ID: {account['account_id']}\n"
    )

    print(
        f"[LOGIN] "
        f"{account['username']} "
        f"({account['account_id']}) "
        f"connected as Client {client_id}"
    )


# ============================================================
# SHOW REGISTERED ACCOUNTS
# ============================================================

def show_registered_accounts(client_socket):

    with accounts_lock:

        if not accounts:

            send_text(
                client_socket,
                "Registered accounts: none\n"
            )

            return

        lines = ["Registered accounts:"]

        for account in accounts.values():

            lines.append(
                f"Account ID: {account['account_id']} "
                f"| Username: {account['username']}"
            )

    send_text(
        client_socket,
        "\n".join(lines) + "\n"
    )


# ============================================================
# FIND ACCOUNT BY PERMANENT ID
# ============================================================

def find_account_by_id(account_id):

    with accounts_lock:

        for account in accounts.values():

            if account["account_id"].upper() == account_id.upper():

                return account

    return None


# ============================================================
# FIND CONNECTED CLIENT BY ACCOUNT ID
# ============================================================

def find_client_by_account_id(account_id):

    with clients_lock:

        for client_id, info in clients.items():

            if info.get("account_id") == account_id:

                return client_id, info

    return None, None


# ============================================================
# SEND USER LIST
#
# Keeps the old numeric Client ID in the output so the current
# Phase 2 GUI can continue to understand the list.
#
# Example:
#
# ID: 1001 | Account ID: SC100001 | Username: Aman
# ============================================================

def send_user_list(client_socket):

    with clients_lock:
        snapshot = list(clients.items())

    lines = ["Connected users:"]

    for client_id, info in snapshot:

        address = info["address"]

        account_id = info.get(
            "account_id",
            "NOT_LOGGED_IN"
        )

        username = info.get(
            "username",
            "Guest"
        )

        lines.append(
            f"ID: {client_id} "
            f"| Account ID: {account_id} "
            f"| Username: {username} "
            f"| Address: {address[0]}:{address[1]}"
        )

    send_text(
        client_socket,
        "\n".join(lines) + "\n"
    )


# ============================================================
# SEND PRIVATE MESSAGE
#
# Supports:
#
# /msg 1002 Hello
#
# OR
#
# /msg SC100002 Hello
#
# ============================================================

def send_private_message(sender_id, target_identifier, text):

    # --------------------------------------------------------
    # Get sender
    # --------------------------------------------------------

    with clients_lock:

        sender_info = clients.get(sender_id)

    if sender_info is None:
        return

    # --------------------------------------------------------
    # Find target
    # --------------------------------------------------------

    target_client_id = None
    target_info = None

    # --------------------------------------------------------
    # Old numeric temporary Client ID
    # --------------------------------------------------------

    try:

        target_client_id = int(
            target_identifier
        )

        with clients_lock:

            target_info = clients.get(
                target_client_id
            )

    except ValueError:

        # ----------------------------------------------------
        # Permanent Account ID
        # ----------------------------------------------------

        if target_identifier.upper().startswith("SC"):

            target_client_id, target_info = (
                find_client_by_account_id(
                    target_identifier.upper()
                )
            )

        else:

            target_client_id = None
            target_info = None

    # --------------------------------------------------------
    # Target offline
    # --------------------------------------------------------

    if target_info is None:

        send_text(
            sender_info["socket"],
            f"USER_OFFLINE: "
            f"{target_identifier}\n"
        )

        return

    # --------------------------------------------------------
    # Prepare message
    #
    # Encryption will be added in Phase 7.
    # --------------------------------------------------------

    sender_account_id = sender_info.get(
        "account_id",
        f"CLIENT_{sender_id}"
    )

    sender_username = sender_info.get(
        "username",
        f"Client {sender_id}"
    )

    payload = (
        f"[PRIVATE from {sender_username} "
        f"({sender_account_id})] {text}"
    )

    # --------------------------------------------------------
    # Send to recipient
    # --------------------------------------------------------

    if not send_text(
        target_info["socket"],
        payload
    ):

        send_text(
            sender_info["socket"],
            f"USER_OFFLINE: "
            f"{target_identifier}\n"
        )

        return

    # --------------------------------------------------------
    # Send confirmation to sender
    # --------------------------------------------------------

    send_text(
        sender_info["socket"],
        f"[YOU -> {target_identifier}] {text}"
    )


# ============================================================
# BROADCAST SYSTEM MESSAGE
# ============================================================

def broadcast_system(message, exclude_id=None):

    with clients_lock:
        snapshot = list(clients.items())

    for client_id, info in snapshot:

        if (
            exclude_id is not None
            and client_id == exclude_id
        ):
            continue

        send_text(
            info["socket"],
            message
        )


# ============================================================
# COMMAND HANDLER
# ============================================================

def handle_command(client_id, command):

    command = command.strip()

    if not command:
        return

    # --------------------------------------------------------
    # Get client
    # --------------------------------------------------------

    with clients_lock:

        client_info = clients.get(
            client_id
        )

    if client_info is None:
        return

    client_socket = client_info["socket"]

    # ========================================================
    # PHASE 3.1 - REGISTER
    #
    # /register username password
    # ========================================================

    if command.lower().startswith(
        "/register "
    ):

        parts = command.split(
            " ",
            2
        )

        if len(parts) != 3:

            send_text(
                client_socket,
                "REGISTRATION_ERROR: "
                "Usage: /register <username> <password>\n"
            )

            return

        _, username, password = parts

        register_account(
            client_socket,
            username,
            password
        )

        return

    # ========================================================
    # PHASE 3.2 - LOGIN
    #
    # /login username password
    # ========================================================

    if command.lower().startswith(
        "/login "
    ):

        parts = command.split(
            " ",
            2
        )

        if len(parts) != 3:

            send_text(
                client_socket,
                "LOGIN_FAILED: "
                "Usage: /login <username> <password>\n"
            )

            return

        _, username, password = parts

        login_account(
            client_id,
            client_socket,
            username,
            password
        )

        return

    # ========================================================
    # LOGOUT
    # ========================================================

    if command.lower() == "/logout":

        with clients_lock:

            client_info = clients.get(
                client_id
            )

            if client_info is not None:

                username = client_info.get(
                    "username"
                )

                account_id = client_info.get(
                    "account_id"
                )

                client_info["logged_in"] = False
                client_info["username"] = None
                client_info["account_id"] = None

            else:

                username = None
                account_id = None

        if username:

            print(
                f"[LOGOUT] "
                f"{username} ({account_id}) "
                f"from Client {client_id}"
            )

        send_text(
            client_socket,
            "LOGOUT_SUCCESS: Logged out.\n"
        )

        return

    # ========================================================
    # SHOW ACCOUNTS
    # ========================================================

    if command.lower() == "/accounts":

        show_registered_accounts(
            client_socket
        )

        return

    # ========================================================
    # EXISTING PHASE 2 COMMANDS
    # ========================================================

    if command.lower() == "/help":

        send_text(
            client_socket,
            "Commands:\n"
            "/help\n"
            "/users\n"
            "/accounts\n"
            "/register <username> <password>\n"
            "/login <username> <password>\n"
            "/logout\n"
            "/msg <ID or AccountID> <message>\n"
            "/broadcast <message>\n"
            "/quit\n"
        )

        return

    # ========================================================
    # USERS
    # ========================================================

    if command.lower() == "/users":

        send_user_list(
            client_socket
        )

        return

    # ========================================================
    # PRIVATE MESSAGE
    #
    # /msg 1002 Hello
    #
    # OR
    #
    # /msg SC100002 Hello
    # ========================================================

    if command.lower().startswith(
        "/msg "
    ):

        parts = command.split(
            " ",
            2
        )

        if len(parts) < 3:

            send_text(
                client_socket,
                "Usage: /msg <ID or AccountID> <message>\n"
            )

            return

        target_identifier = parts[1]
        text = parts[2].strip()

        if not text:

            send_text(
                client_socket,
                "Message cannot be empty.\n"
            )

            return

        send_private_message(
            client_id,
            target_identifier,
            text
        )

        return

    # ========================================================
    # BROADCAST
    # ========================================================

    if command.lower().startswith(
        "/broadcast "
    ):

        text = command[
            len("/broadcast "):
        ].strip()

        if not text:

            send_text(
                client_socket,
                "Broadcast cannot be empty.\n"
            )

            return

        sender_name = client_info.get(
            "username"
        )

        if sender_name is None:

            sender_name = (
                f"Client {client_id}"
            )

        broadcast_system(
            f"[BROADCAST from {sender_name}] {text}",
            exclude_id=client_id
        )

        return

    # ========================================================
    # QUIT
    # ========================================================

    if command.lower() == "/quit":

        raise ConnectionAbortedError

    # ========================================================
    # UNKNOWN COMMAND
    # ========================================================

    send_text(
        client_socket,
        "Unknown command. "
        "Type /help for available commands.\n"
    )


# ============================================================
# CLIENT HANDLER
# ============================================================

def client_handler(client_socket, address):

    # --------------------------------------------------------
    # Generate temporary connection ID
    # --------------------------------------------------------

    client_id = generate_client_id()

    # --------------------------------------------------------
    # Store connection
    # --------------------------------------------------------

    with clients_lock:

        clients[client_id] = {
            "socket": client_socket,
            "address": address,

            # Account information
            "account_id": None,
            "username": None,
            "logged_in": False,
        }

    print(
        f"[CONNECTED] "
        f"Client {client_id} "
        f"from {address[0]}:{address[1]}"
    )

    # --------------------------------------------------------
    # Tell client its temporary connection ID
    # --------------------------------------------------------

    send_text(
        client_socket,
        f"Your Client ID is: {client_id}\n"
    )

    # --------------------------------------------------------
    # Notify other clients
    # --------------------------------------------------------

    broadcast_system(
        f"Client {client_id} joined the chat.",
        exclude_id=client_id
    )

    # --------------------------------------------------------
    # Receive loop
    # --------------------------------------------------------

    try:

        while True:

            data = client_socket.recv(
                BUFFER_SIZE
            )

            if not data:
                break

            message = data.decode(
                "utf-8",
                errors="replace"
            )

            print(
                f"[CLIENT {client_id}] "
                f"{message!r}"
            )

            # ------------------------------------------------
            # Current protocol is line based.
            #
            # Proper message framing comes in Phase 5.
            # ------------------------------------------------

            for command in message.splitlines():

                try:

                    handle_command(
                        client_id,
                        command
                    )

                except ConnectionAbortedError:

                    raise

    except (
        ConnectionResetError,
        BrokenPipeError,
        ConnectionAbortedError,
        OSError
    ):

        pass

    # --------------------------------------------------------
    # Disconnect cleanup
    # --------------------------------------------------------

    finally:

        with clients_lock:

            client_info = clients.pop(
                client_id,
                None
            )

        try:

            client_socket.shutdown(
                socket.SHUT_RDWR
            )

        except OSError:

            pass

        try:

            client_socket.close()

        except OSError:

            pass

        # ----------------------------------------------------
        # Print disconnect information
        # ----------------------------------------------------

        if client_info:

            username = client_info.get(
                "username"
            )

            account_id = client_info.get(
                "account_id"
            )

            if username:

                print(
                    f"[DISCONNECTED] "
                    f"Client {client_id} "
                    f"({username} / {account_id})"
                )

            else:

                print(
                    f"[DISCONNECTED] "
                    f"Client {client_id}"
                )

        # ----------------------------------------------------
        # Notify other clients
        # ----------------------------------------------------

        broadcast_system(
            f"Client {client_id} left the chat.",
            exclude_id=client_id
        )


# ============================================================
# MAIN SERVER
# ============================================================

def main():

    server_socket = socket.socket(
        socket.AF_INET,
        socket.SOCK_STREAM
    )

    server_socket.setsockopt(
        socket.SOL_SOCKET,
        socket.SO_REUSEADDR,
        1
    )

    server_socket.bind(
        (HOST, PORT)
    )

    server_socket.listen(10)

    print("=" * 60)
    print(" SecureChat Server - Phase 3.3")
    print("=" * 60)
    print(
        f"Server listening on "
        f"{HOST}:{PORT}"
    )
    print(
        "Registration:"
        " /register <username> <password>"
    )
    print(
        "Login:"
        " /login <username> <password>"
    )
    print(
        "Permanent account IDs:"
        " SC100001, SC100002, ..."
    )
    print(
        "Accounts are stored in RAM only."
    )
    print(
        "Permanent SQLite storage comes in Phase 4."
    )
    print("=" * 60)

    try:

        while True:

            client_socket, address = (
                server_socket.accept()
            )

            threading.Thread(
                target=client_handler,
                args=(
                    client_socket,
                    address
                ),
                daemon=True
            ).start()

    except KeyboardInterrupt:

        print(
            "\nServer shutting down..."
        )

    finally:

        with clients_lock:

            snapshot = list(
                clients.values()
            )

            clients.clear()

        for info in snapshot:

            try:

                info["socket"].shutdown(
                    socket.SHUT_RDWR
                )

            except OSError:

                pass

            try:

                info["socket"].close()

            except OSError:

                pass

        server_socket.close()

        print(
            "Server stopped."
        )


# ============================================================
# START SERVER
# ============================================================

if __name__ == "__main__":
    main()