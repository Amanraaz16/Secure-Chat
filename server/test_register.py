import socket

HOST = "127.0.0.1"
PORT = 8080

sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
sock.connect((HOST, PORT))

print(sock.recv(4096).decode())

while True:
    command = input(">>> ")

    if command.lower() == "/quit":
        break

    sock.sendall((command + "\n").encode())

    response = sock.recv(4096).decode()
    print(response)

sock.close()