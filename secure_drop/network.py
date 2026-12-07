import json
import re
import socket
import subprocess
import threading
import time 

DISCOVERY_PORT = 50000   # clients listens for pings on this UDP port
BUFFER_SIZE = 4096
DISCOVERY_TIMEOUT = 2 # waiting time for replies 


def make_listener_socket():
    """Binding a socket to listen for pings"""
    # create udp socket bound to discovery port
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    # let two clients on the same machine both bind the same port (for local testing)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if hasattr(socket, "SO_REUSEPORT"):
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
    sock.bind(("", DISCOVERY_PORT))   # listen on every network interface
    return sock


def listen(my_port):
    """Get pings and respond with pongs"""
    # answer every ping, saying who is responding 
    sock = make_listener_socket()
    while True:
        data, addr = sock.recvfrom(BUFFER_SIZE)   # addr is the senders (ip, port)
        try:
            msg = json.loads(data.decode())
        except (ValueError, UnicodeDecodeError):
            continue   # ignore anything that isn't our JSON format

        if msg.get("type") == "ping":
            reply = {"type": "pong", "port": my_port}
            sock.sendto(json.dumps(reply).encode(), addr)


def start_listener(my_port):
    """Starts listening for pings to check online contacts"""
    # run in background so it doesnt interfere with the shell
    thread = threading.Thread(target=listen, args=(my_port,), daemon=True)
    thread.start()

def broadcast_addresses():
    addresses = ["255.255.255.255"]
    try:
        out = subprocess.run(["ifconfig"], capture_output=True, text=True).stdout
        addresses += re.findall(r"broadcast (\d+\.\d+\.\d+\.\d+)", out)
    except OSError:
        pass
    return addresses

def discover():
    # Broadcast a ping and collect replies, returns a list of (ip, tl_port) for everyone who answered
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)   # allow sending to the broadcast address

    ping = {"type": "ping"}
    for address in broadcast_addresses():
        try:
            sock.sendto(json.dumps(ping).encode(), (address, DISCOVERY_PORT))
        except OSError:
            pass

    online = []
    deadline = time.monotonic() + DISCOVERY_TIMEOUT
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        sock.settimeout(remaining)   # wait only as long as is left
        try:
            data, addr = sock.recvfrom(BUFFER_SIZE)
        except socket.timeout:
            break
        try:
            msg = json.loads(data.decode())
        except (ValueError, UnicodeDecodeError):
            continue
        if msg.get("type") == "pong" and "port" in msg and (addr[0], msg["port"]) not in online:
            online.append((addr[0], msg["port"]))   # remember their IP and TLS port

    sock.close()
    return online