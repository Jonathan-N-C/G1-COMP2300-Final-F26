import json
import socket
import struct
import hashlib
import os
import threading
from Crypto.Cipher import AES, PKCS1_OAEP
from os import urandom

CHUNK_SIZE = 64 * 1024 # sending files 64kb at a time
RECEIVE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "received")

def recv_exact(sock, n):
    data = b""
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            raise ConnectionError("connection closed early")
        data += chunk
    return data

def send_msg(sock,msg):
    body = json.dumps(msg).encode()
    sock.sendall(struct.pack("!I", len(body)) + body)

def recv_msg(sock):
    length = struct.unpack("!I", recv_exact(sock, 4))[0]
    return json.loads(recv_exact(sock, length).decode())

def make_server_socket():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("", 0))
    sock.listen()
    return sock, sock.getsockname()[1]

def receive_file(conn, ask):
    request = recv_msg(conn)
    if request.get("type") != "request":
        return
    if not ask(request):
        send_msg(conn, {"type": "reject"})
        return
    send_msg(conn, {"type": "accept"})

    os.makedirs(RECEIVE_DIR, exist_ok=True)
    filename = os.path.basename(request["filename"])
    path = os.path.join(RECEIVE_DIR, filename)
    hasher = hashlib.sha256()
    try:
        with open(path, "wb") as file:
            remaining = request["size"]
            while remaining > 0:
                chunk = conn.recv(min(CHUNK_SIZE, remaining))
                if not chunk:
                    raise ConnectionError("connection closed early")
                file.write(chunk)
                hasher.update(chunk)
                remaining -= len(chunk)
            done = recv_msg(conn)
    except(ConnectionError, OSError, ValueError):
        if os.path.exists(path):
            os.remove(path)
        raise
    if done.get("type") == "done" and done.get("sha256") == hasher.hexdigest():
        send_msg(conn, {"type": "ok"})
        print(f"\nFile received and saved to {path}")
    else:
        os.remove(path)
        send_msg(conn, {"type": "fail"})

def serve(server_sock, ask):
    while True:
        conn, addr = server_sock.accept()
        with conn:
            try:
                receive_file(conn, ask)
            except(ConnectionError, OSError, ValueError, KeyError, TypeError):
                pass

def start_receiver(server_sock, ask):
    threading.Thread(target=serve, args=(server_sock, ask), daemon=True).start()

# send file to receiver at (ip, port) 
def send_file(ip, port, my_email, path):
    with socket.create_connection((ip, port), timeout=90) as sock:
        send_msg(sock, {"type": "request", "email": my_email,
                        "filename": os.path.basename(path),
                        "size": os.path.getsize(path)})
        if recv_msg(sock).get("type") != "accept":
            return "rejected"
        print("Contact has accepted the transfer request.")

        hasher = hashlib.sha256()
        with open(path, "rb") as file:
            while True:
                chunk = file.read(CHUNK_SIZE)
                if not chunk:
                    break
                sock.sendall(chunk)
                hasher.update(chunk)
        send_msg(sock, {"type": "done", "sha256": hasher.hexdigest()})

        return "ok" if recv_msg(sock).get("type") == "ok" else "fail"

# encrypts file to send to an online mutual contact
def encryptFile(receiver, dataFile):
    # get recipient id_rsa.pub
    
    # decrypt id_rsa.pub
    
    # encrypt data with aes
    with open(dataFile, "r") as file:
        data = file.read()
    key = urandom(16)
    aes_enc = AES.new(key, AES.MODE_GCM)
    ciphertext, tag = aes_enc.encrypt_and_digest(data)
    nonce = aes_enc.nonce

    # encrypt aes key with id_rsa.pub
    
    # send file in format: aes key -> encrypted data
    
    return
