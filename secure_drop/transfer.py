import json
import socket
import struct
import hashlib
import os
import secrets

CHUNK_SIZE = 64 * 1024 # sending files 64kb at a time
TRANSFER_TIMEOUT = 90 # in seconds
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

def send_chunk(sock, seq, data):
    sock.sendall(struct.pack("!QI", seq, len(data)) + data)

def recv_chunk(sock):
    seq, length = struct.unpack("!QI", recv_exact(sock, 12))
    if length > CHUNK_SIZE:
        raise ValueError("chunk too big")
    return seq, recv_exact(sock, length)

#receiver side, the request is the first message (already read in auth)
def receive_file(conn, ask, request):
    if not ask (request):
        send_msg(conn, {"type": "reject"})
        return
    send_msg(conn, {"type": "accept"})

    os.makedirs(RECEIVE_DIR, exist_ok=True)
    filename = os.path.basename(request["filename"])
    path = os.path.join(RECEIVE_DIR, filename)
    hasher = hashlib.sha256()
    expected_seq = request["seq"] # random start number which is chosen by the sender
    try:
        with open(path, "wb") as file:
            remaining = request["size"]
            while remaining > 0:
                seq, chunk = recv_chunk(conn)
                if seq != expected_seq: # chunk which is replayed, dropped or reordered
                    raise ValueError("wrong sequence number")
                expected_seq += 1
                file.write(chunk)
                hasher.update(chunk)
                remaining -= len(chunk)
            done = recv_msg(conn)
    except(ConnectionError, OSError,ValueError, struct.error):
        if os.path.exists(path):
            os.remove(path)
        raise
    if done.get("type") == "done" and done.get("seq") == expected_seq and done.get("sha256") == hasher.hexdigest():
        send_msg(conn, {"type": "ok"})
        print(f"\nFile received and saved to {path}")
    else:
        os.remove(path)
        send_msg(conn, {"type": "fail"})


# send file to receiver at (ip, port) 
def send_file(sock, path):
    with sock:
        sock.settimeout(TRANSFER_TIMEOUT) # the one receiving needs time to choose y/n
        seq = secrets.randbelow(2**32) # random start, so old messages can't be replaced
        send_msg(sock, {"type": "request", "filename": os.path.basename(path), "size": os.path.getsize(path), "seq": seq})
        if recv_msg(sock).get("type") != "accept":
            return "rejected"
        print("Contact has accepted the transfer request.")

        hasher = hashlib.sha256()
        with open(path, "rb") as file:
            while True:
                chunk = file.read(CHUNK_SIZE)
                if not chunk:
                    break
                send_chunk(sock, seq, chunk)
                seq += 1
                hasher.update(chunk)
        send_msg(sock, {"type": "done", "seq": seq, "sha256": hasher.hexdigest()})

        return "ok" if recv_msg(sock).get("type") == "ok" else "fail"