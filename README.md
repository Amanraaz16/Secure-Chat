# SecureChat

A TCP chat application written in Python for the Computer Networks (CN) project.
A multi-threaded server handles accounts, private messages and file sharing, and a desktop
client (PySide6) gives users a clean chat window with light and dark themes.

## Features

- **Accounts:** register and log in with a username and password. Every account gets a permanent ID such as `SC100001`.
- **Safe password storage:** the server never stores the password itself, only a salted PBKDF2-SHA256 hash (200,000 rounds).
- **One session per account:** logging in twice with the same account is refused.
- **Private messages:** chat with any online user by account ID.
- **Online users list:** updates automatically when someone logs in or leaves, with search.
- **File sharing:** send PDFs, images and other files up to 10 MB. Images can also be pasted into the message box.
- **Emoji picker, light and dark themes, unread counters and contact names.**

## Project structure

```
SecureChat/
├── server/
│   └── server1.py        # the server (run this first)
└── client/
    └── gui_client1.py    # the chat window (run one copy per user)
```

## Requirements

- Python 3.10 or newer
- PySide6 for the client: `pip install PySide6`

The server uses only the Python standard library.

## How to run

1. Start the server:

   ```
   cd server
   python server1.py
   ```

2. Start a client (open a new terminal for every user):

   ```
   cd client
   python gui_client1.py
   ```

3. Click **Create a new account**, register, then log in.
4. Pick a user from the list on the left and start chatting. Use the paperclip button to send a file.

### Two computers on the same network

1. On the server computer, find its IP address with `ipconfig` (Windows).
2. In `client/gui_client1.py`, change `HOST = "127.0.0.1"` to that IP address.
3. Allow port **8080** in the Windows firewall on the server computer.

## How it works

The client and server talk over one TCP connection (port 8080) using text lines that end with a newline.
TCP is a stream of bytes, so both sides collect incoming bytes in a buffer and only act on complete lines.
The server runs one thread per client and uses a lock on every socket so two threads never write to it at once.

| Command (client to server) | Meaning |
|----------------------------|---------|
| `/register <username> <password>` | create an account |
| `/login <username> <password>` | log in |
| `/users` | get the list of online users |
| `/msg <AccountID> <text>` | private message |
| `/file <AccountID> <filename> <mime> <base64>` | send a file |
| `/whoami`, `/accounts`, `/help`, `/quit` | information and exit |

The server answers with lines such as `LOGIN_SUCCESS`, `USERS|SC100001|aman;SC100002|akash`,
`[PRIVATE from aman (SC100001)] text` and `[FILE from ...]`.
Files travel as base64 text inside one line, so file names are sent without spaces (spaces become `_`).

## Limitations

- **Messages are not encrypted.** Passwords are stored as hashes on the server, but the connection itself is plain TCP, so text and passwords are visible to anyone who can capture the traffic. TLS would be the next step.
- **Accounts are kept in memory only.** They are lost when the server restarts. A database (for example SQLite) is the planned next step.
- **Private messages only.** There is no group chat.
- **Files are limited to 10 MB** and sent as base64, which makes them about one third larger on the wire. Empty (0-byte) files are not accepted.

## Author

Aman Raj, B.Tech CSE, Vivekananda Global University