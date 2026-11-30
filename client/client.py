import socket
import threading


# ============================================================
# CLIENT CONFIGURATION
# ============================================================

SERVER_IP = "127.0.0.1"
SERVER_PORT = 8080


# ============================================================
# GLOBAL SOCKET
# ============================================================

client_socket = None

running = True


# ============================================================
# RECEIVE MESSAGES
# ============================================================

def receive_messages():

    global running

    while running:

        try:

            data = client_socket.recv(4096)


            if not data:

                print(
                    "\n[SERVER] Connection closed."
                )

                running = False

                break


            message = data.decode(
                "utf-8",
                errors="replace"
            )


            print("\n" + message)

            print("You: ", end="", flush=True)


        except ConnectionResetError:

            print(
                "\n[SERVER] Connection lost."
            )

            running = False

            break


        except OSError:

            break


        except Exception as e:

            print(
                f"\n[ERROR] {e}"
            )

            running = False

            break


# ============================================================
# SEND MESSAGE
# ============================================================

def send_message(message):

    try:

        client_socket.sendall(
            message.encode("utf-8")
        )

        return True


    except Exception as e:

        print(
            f"\n[ERROR] Failed to send: {e}"
        )

        return False


# ============================================================
# MAIN CLIENT
# ============================================================

def start_client():

    global client_socket
    global running


    # --------------------------------------------------------
    # Create socket
    # --------------------------------------------------------

    client_socket = socket.socket(
        socket.AF_INET,
        socket.SOCK_STREAM
    )


    # --------------------------------------------------------
    # Connect
    # --------------------------------------------------------

    print(
        "Connecting to server..."
    )


    try:

        client_socket.connect(
            (
                SERVER_IP,
                SERVER_PORT
            )
        )


    except ConnectionRefusedError:

        print(
            "Could not connect to server."
        )

        return


    except Exception as e:

        print(
            f"Connection error: {e}"
        )

        return


    print(
        "Connected successfully!\n"
    )


    # --------------------------------------------------------
    # Receiving thread
    # --------------------------------------------------------

    receive_thread = threading.Thread(
        target=receive_messages,
        daemon=True
    )


    receive_thread.start()


    # --------------------------------------------------------
    # Sending loop
    # --------------------------------------------------------

    try:

        while running:

            message = input("You: ")


            if not message:

                continue


            success = send_message(
                message
            )


            if not success:

                break


            if message == "/quit":

                break


    except KeyboardInterrupt:

        print(
            "\nDisconnecting..."
        )


    finally:

        running = False


        try:

            client_socket.shutdown(
                socket.SHUT_RDWR
            )

        except:

            pass


        client_socket.close()


        print(
            "Disconnected."
        )


# ============================================================
# PROGRAM START
# ============================================================

if __name__ == "__main__":

    start_client()