import socket
import threading
import re
import hashlib
import hmac
import os
import base64

HOST = "0.0.0.0"
PORT = 8080
BUFFER_SIZE = 65536
MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_COMMAND_SIZE = 15 * 1024 * 1024

# ------------------------------------------------------------------
# Server state
# ------------------------------------------------------------------
clients = {}  # client_id -> session info
clients_lock = threading.Lock()

accounts = {}  # lowercase username -> account info
accounts_lock = threading.Lock()
next_account_id = 100001
account_id_lock = threading.Lock()

next_client_id = 1001
client_id_lock = threading.Lock()


def generate_client_id():
    global next_client_id
    with client_id_lock:
        value = next_client_id
        next_client_id += 1
        return value


def generate_account_id():
    global next_account_id
    with account_id_lock:
        value = f"SC{next_account_id}"
        next_account_id += 1
        return value


def hash_password(password, salt=None):
    if salt is None:
        salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, 200_000
    )
    return salt.hex(), digest.hex()


def valid_username(username):
    return re.fullmatch(r"[A-Za-z0-9_]{3,20}", username) is not None


def valid_password(password):
    return 6 <= len(password) <= 72


def get_send_lock(client_id):
    with clients_lock:
        info = clients.get(client_id)
        return info.get("send_lock") if info else None


def send_text(sock, text, send_lock=None):
    """Send one complete newline-delimited protocol frame.

    A per-socket lock is important because this server has multiple worker
    threads that can write to the same TCP connection (for example, /users
    refresh and a login/broadcast occurring at nearly the same time).
    """
    try:
        if not text.endswith("\n"):
            text += "\n"
        data = text.encode("utf-8")
        if send_lock is None:
            sock.sendall(data)
        else:
            with send_lock:
                sock.sendall(data)
        return True
    except (ConnectionResetError, BrokenPipeError, OSError):
        return False


def reply_to_client(client_id, text):
    with clients_lock:
        info = clients.get(client_id)
    if not info:
        return False
    return send_text(info["socket"], text, info.get("send_lock"))


# ------------------------------------------------------------------
# Accounts
# ------------------------------------------------------------------
def register_account(sock, username, password):
    username = username.strip()
    if not valid_username(username):
        send_text(
            sock,
            "REGISTRATION_ERROR: Username must be 3-20 characters and use only letters, numbers, or _.",
        )
        return
    if not valid_password(password):
        send_text(
            sock,
            "REGISTRATION_ERROR: Password must be between 6 and 72 characters.",
        )
        return

    key = username.lower()
    with accounts_lock:
        if key in accounts:
            send_text(sock, "REGISTRATION_ERROR: Username already exists.")
            return
        account_id = generate_account_id()
        salt, password_hash = hash_password(password)
        accounts[key] = {
            "account_id": account_id,
            "username": username,
            "salt": salt,
            "password_hash": password_hash,
        }

    send_text(
        sock,
        f"REGISTRATION_SUCCESS: Account created for {username}. Account ID: {account_id}",
    )
    print(f"[ACCOUNT] Registered {username} -> {account_id}")


def login_account(client_id, username, password):
    key = username.strip().lower()
    with accounts_lock:
        account = accounts.get(key)

    if account is None:
        reply_to_client(client_id, "LOGIN_FAILED: Invalid username or password.")
        return False

    salt = bytes.fromhex(account["salt"])
    _, password_hash = hash_password(password, salt)
    if not hmac.compare_digest(password_hash, account["password_hash"]):
        reply_to_client(client_id, "LOGIN_FAILED: Invalid username or password.")
        return False

    account_id = account["account_id"]

    # One active session per account.
    with clients_lock:
        for cid, other in clients.items():
            if (
                cid != client_id
                and other.get("logged_in")
                and other.get("account_id") == account_id
            ):
                sock = clients[client_id]["socket"]
                lock = clients[client_id].get("send_lock")
                send_text(
                    sock,
                    "LOGIN_FAILED: This account is already logged in.",
                    lock,
                )
                print(
                    f"[LOGIN BLOCKED] {account['username']} ({account_id}) already online on client {cid}"
                )
                return False

        current = clients.get(client_id)
        if current is None:
            return False
        current["account_id"] = account_id
        current["username"] = account["username"]
        current["logged_in"] = True
        send_lock = current.get("send_lock")
        sock = current["socket"]

    send_text(
        sock,
        f"LOGIN_SUCCESS: Welcome {account['username']}. Account ID: {account_id}",
        send_lock,
    )
    print(
        f"[ACCOUNT] Login {account['username']} -> {account_id} on client {client_id}"
    )

    # Send the current list directly to this connection first.
    send_user_list(sock, client_id)
    # Then notify everyone using the same consistent snapshot.
    broadcast_user_lists()
    return True


# ------------------------------------------------------------------
# User list / sessions
# ------------------------------------------------------------------
def build_users_payload():
    """Build a single snapshot of all currently authenticated users."""
    with clients_lock:
        rows = [
            (info.get("account_id"), info.get("username"))
            for info in clients.values()
            if info.get("logged_in") and info.get("account_id")
        ]

    rows.sort(key=lambda pair: pair[0])
    return "USERS|" + ";".join(f"{aid}|{username}" for aid, username in rows)


def send_user_list(sock, client_id=None):
    payload = build_users_payload()
    lock = get_send_lock(client_id) if client_id is not None else None
    send_text(sock, payload, lock)


def broadcast_user_lists():
    payload = build_users_payload()

    with clients_lock:
        recipients = [
            (info["socket"], info.get("send_lock"))
            for info in clients.values()
            if info.get("logged_in")
        ]

    for sock, send_lock in recipients:
        send_text(sock, payload, send_lock)


# ------------------------------------------------------------------
# Target resolution / messaging
# ------------------------------------------------------------------
def resolve_target(target):
    target = target.strip().upper()
    with clients_lock:
        if target.startswith("SC"):
            for cid, info in clients.items():
                if (
                    info.get("logged_in")
                    and info.get("account_id")
                    and info["account_id"].upper() == target
                ):
                    return cid, info.copy()
        else:
            try:
                cid = int(target)
            except ValueError:
                return None, None
            info = clients.get(cid)
            if info and info.get("logged_in"):
                return cid, info.copy()
    return None, None


def get_session(client_id):
    with clients_lock:
        info = clients.get(client_id)
        return info.copy() if info else None


def send_private_message(sender_id, target, text):
    sender_info = get_session(sender_id)
    target_id, target_info = resolve_target(target)

    if not sender_info:
        return

    if not target_info:
        reply_to_client(sender_id, f"USER_OFFLINE: {target}")
        return

    sender_name = sender_info.get("username", "Unknown")
    sender_account = sender_info.get("account_id", str(sender_id))
    target_lock = target_info.get("send_lock")

    payload = f"[PRIVATE from {sender_name} ({sender_account})] {text}"
    if not send_text(target_info["socket"], payload, target_lock):
        reply_to_client(sender_id, f"USER_OFFLINE: {target}")
        return

    reply_to_client(
        sender_id,
        f"[YOU -> {target_info.get('account_id', target)}] {text}",
    )


# ------------------------------------------------------------------
# File transfer
# ------------------------------------------------------------------
def send_file(sender_id, target, filename, mime, encoded):
    sender_info = get_session(sender_id)
    if not sender_info:
        return

    if len(encoded) > ((MAX_FILE_SIZE * 4 // 3) + 100000):
        reply_to_client(sender_id, "FILE_ERROR: File is too large (maximum 10 MB).")
        return

    try:
        raw = base64.b64decode(encoded, validate=True)
    except Exception:
        reply_to_client(sender_id, "FILE_ERROR: Invalid file data.")
        return

    if len(raw) > MAX_FILE_SIZE:
        reply_to_client(sender_id, "FILE_ERROR: File is too large (maximum 10 MB).")
        return

    target_id, target_info = resolve_target(target)
    if not target_info:
        reply_to_client(sender_id, f"USER_OFFLINE: {target}")
        return

    filename = os.path.basename(filename).replace("\n", " ").replace("\r", " ")[:180]
    mime = mime.replace("\n", " ").replace("\r", " ")[:120]
    sender_name = sender_info.get("username", "Unknown")
    sender_account = sender_info.get("account_id", str(sender_id))

    # Keep the existing Phase 3.5 file protocol so the current GUI remains
    # compatible and the receiver gets Open / Save As support.
    payload = f"[FILE from {sender_name} ({sender_account})] {filename}|{mime}|{encoded}"
    if not send_text(target_info["socket"], payload, target_info.get("send_lock")):
        reply_to_client(sender_id, f"FILE_ERROR: Could not deliver file to {target}")
        return

    reply_to_client(
        sender_id,
        f"[FILE_SENT -> {target_info.get('account_id', target)}] {filename}",
    )
    print(
        f"[FILE] {sender_account} -> {target_info.get('account_id')} : {filename} ({len(raw)} bytes)"
    )


# ------------------------------------------------------------------
# Command handling
# ------------------------------------------------------------------
def handle_command(client_id, command):
    command = command.strip()
    if not command:
        return

    info = get_session(client_id)
    if not info:
        return

    lower = command.lower()

    if lower.startswith("/register "):
        parts = command.split(" ", 2)
        if len(parts) != 3:
            reply_to_client(client_id, "REGISTRATION_ERROR: Usage: /register <username> <password>")
        else:
            register_account(info["socket"], parts[1], parts[2])
        return

    if lower.startswith("/login "):
        parts = command.split(" ", 2)
        if len(parts) != 3:
            reply_to_client(client_id, "LOGIN_ERROR: Usage: /login <username> <password>")
        else:
            login_account(client_id, parts[1], parts[2])
        return

    if lower == "/users":
        if not info.get("logged_in"):
            reply_to_client(client_id, "LOGIN_REQUIRED: Please login first.")
            return
        send_user_list(info["socket"], client_id)
        return

    if lower == "/whoami":
        if not info.get("logged_in"):
            reply_to_client(client_id, "LOGIN_REQUIRED: Please login first.")
        else:
            reply_to_client(
                client_id,
                f"SESSION|{info['account_id']}|{info['username']}|CLIENT:{client_id}",
            )
        return

    if lower.startswith("/msg "):
        parts = command.split(" ", 2)
        if len(parts) < 3:
            reply_to_client(client_id, "Usage: /msg <AccountID> <message>")
            return
        if not info.get("logged_in"):
            reply_to_client(client_id, "LOGIN_REQUIRED: Please login first.")
            return
        send_private_message(client_id, parts[1], parts[2].strip())
        return

    if lower.startswith("/file "):
        # /file <target> <filename> <mime> <base64>
        parts = command.split(" ", 4)
        if len(parts) != 5:
            reply_to_client(client_id, "FILE_ERROR: Invalid file command.")
            return
        if not info.get("logged_in"):
            reply_to_client(client_id, "LOGIN_REQUIRED: Please login first.")
            return
        send_file(client_id, parts[1], parts[2], parts[3], parts[4])
        return

    if lower == "/accounts":
        with accounts_lock:
            lines = ["Registered accounts:"]
            if accounts:
                for account in sorted(accounts.values(), key=lambda a: a["account_id"]):
                    lines.append(
                        f"Account ID: {account['account_id']} | Username: {account['username']}"
                    )
            else:
                lines.append("none")
        reply_to_client(client_id, "\n".join(lines))
        return

    if lower == "/help":
        reply_to_client(
            client_id,
            "Commands: /help /users /whoami /accounts /register <username> <password> /login <username> <password> /msg <AccountID> <message> /file <AccountID> <filename> <mime> <base64> /quit",
        )
        return

    if lower == "/quit":
        raise ConnectionAbortedError

    reply_to_client(client_id, "Unknown command. Type /help for available commands.")


# ------------------------------------------------------------------
# Client worker
# ------------------------------------------------------------------
def client_handler(sock, address):
    client_id = generate_client_id()
    with clients_lock:
        clients[client_id] = {
            "socket": sock,
            "send_lock": threading.Lock(),
            "address": address,
            "account_id": None,
            "username": None,
            "logged_in": False,
        }

    print(f"[CONNECTED] Client {client_id} from {address[0]}:{address[1]}")
    send_text(sock, f"Your Client ID is: {client_id}", get_send_lock(client_id))

    buffer = b""
    was_logged_in = False

    try:
        while True:
            data = sock.recv(BUFFER_SIZE)
            if not data:
                break

            buffer += data
            if len(buffer) > MAX_COMMAND_SIZE:
                reply_to_client(client_id, "PROTOCOL_ERROR: Request too large.")
                break

            # TCP is a stream: collect bytes until a complete newline-framed
            # command is present. A single recv() is not one message.
            while b"\n" in buffer:
                raw, buffer = buffer.split(b"\n", 1)
                if not raw:
                    continue

                command = raw.decode("utf-8", errors="strict")
                print(
                    f"[CLIENT {client_id}] {command[:120]!r}"
                    + ("..." if len(command) > 120 else "")
                )
                handle_command(client_id, command)

                current = get_session(client_id)
                if current:
                    was_logged_in = current.get("logged_in", False)

    except (
        ConnectionResetError,
        BrokenPipeError,
        ConnectionAbortedError,
        UnicodeDecodeError,
        OSError,
    ):
        pass
    finally:
        with clients_lock:
            removed = clients.pop(client_id, None)

        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            sock.close()
        except OSError:
            pass

        print(f"[DISCONNECTED] Client {client_id}")
        if removed and (was_logged_in or removed.get("logged_in")):
            broadcast_user_lists()


# ------------------------------------------------------------------
# Main
# ------------------------------------------------------------------
def main():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((HOST, PORT))
    server.listen(20)

    print("=" * 65)
    print("SecureChat Server - FINAL Phase 3.5")
    print("=" * 65)
    print(f"Server listening on {HOST}:{PORT}")
    print("Accounts are stored in RAM only.")
    print("File transfer limit: 10 MB per file")
    print("User list protocol: USERS|AccountID|Username;...")
    print("Per-client send locking: ENABLED")
    print("Press Ctrl+C to stop the server.")
    print("=" * 65)

    try:
        while True:
            sock, address = server.accept()
            threading.Thread(
                target=client_handler,
                args=(sock, address),
                daemon=True,
            ).start()
    except KeyboardInterrupt:
        print("\nServer shutting down...")
    finally:
        with clients_lock:
            snapshot = list(clients.values())
            clients.clear()

        for info in snapshot:
            try:
                info["socket"].close()
            except OSError:
                pass

        server.close()


if __name__ == "__main__":
    main()
