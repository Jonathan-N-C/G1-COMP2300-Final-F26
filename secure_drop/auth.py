# certificates and challenge signatures for mutual authentication
import os
import ssl
import json
import socket
import threading
import datetime
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
import contact
import database
import network

CA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "ca")
CA_CERT = os.path.join(CA_DIR, "ca.crt")
CA_KEY = os.path.join(CA_DIR, "ca_key.pem")
TLS_TIMEOUT = 5 # seconds to wait for the other side

#CA signs  "this public key belongs to this email" (done at regristration)
#same as "openssl x509 -req ... -CA ca.crt -CAkey ca.key" in the tutorial
#returns the user's certificate as PEM bytes
def create_certificate(email, public_key_pem):
    with open(CA_KEY, "rb") as f:
        ca_key = serialization.load_pem_private_key(f.read(), password=None)
    with open(CA_CERT, "rb") as f:
        ca_cert = x509.load_pem_x509_certificate(f.read())
    user_pub = serialization.load_pem_public_key(public_key_pem.encode())
    now = datetime.datetime.now(datetime.timezone.utc)

    cert = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, email)])).issuer_name(ca_cert.subject).public_key(user_pub).serial_number(x509.random_serial_number()).not_valid_before(now).not_valid_after(now + datetime.timedelta(days=730)).sign(ca_key, hashes.SHA256()))
    return cert.public_bytes(serialization.Encoding.PEM)

#TLS settings for the server side, like loas_ssl_context() in tls_server.py
def load_ssl_context(cert_path, key_path, password):
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    context.verify_flags &= ~ssl.VERIFY_X509_STRICT 
    context.load_cert_chain(certfile=cert_path, keyfile=key_path, password=password)
    context.verify_mode = ssl.CERT_REQUIRED #from teh tutorial (CERT_OPTIONAL)
    context.load_verify_locations(cafile=CA_CERT)
    return context

#TLS settings for the client side, from tutorial (create_tls_socket())
def load_client_ssl_context(cert_path, key_path, password):
    context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=CA_CERT)
    context.verify_flags = context.verify_flags & ~ssl.VERIFY_X509_STRICT
    context.check_hostname = False 
    context.load_cert_chain(certfile=cert_path, keyfile=key_path, password=password) #we show our certificate
    return context

#read the email out of the other side#s verified certificate
def email_from_peer(tls_sock):
    cert = tls_sock.getpeercert()
    for rdn in cert.get("subject", ()):
        for key, value in rdn:
            if key == "commonName":
                return value.lower()
    return None    

#TLS server 
def create_tcp_socket(server_ip, server_port):
    tcp_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    tcp_socket.bind((server_ip, server_port))
    tcp_socket.listen(10) #max of 10 connections
    return tcp_socket

#start the server 
def start_tls_server(session):
    tcp_socket = create_tcp_socket("0.0.0.0", 0)
    threading.Thread(target=accept_clients, args=(tcp_socket, session), daemon=True).start()
    return tcp_socket.getsockname()[1]

#like the while loop in main() of tls_server.py
def accept_clients(tcp_socket, session):
    while True:
        client_socket, client_address = tcp_socket.accept()
        try:
            client_socket.settimeout(TLS_TIMEOUT)
            s_client_socket = session["server_ctx"].wrap_socket(client_socket, server_side=True)
        except (ssl.SSLError, OSError):
            client_socket.close()
            continue
        start_client_handler_thread(s_client_socket, session)

def start_client_handler_thread(client_socket, session):
    thread = threading.Thread(target=handle_client, args=(client_socket, session), daemon=True)
    thread.start()

#tell the other side "yes" or "no": have I added them?
def handle_client(client_socket, session):
    try:
        added = contact.isContact(database.contact_DB, session["aes_key"], email_from_peer(client_socket))
        client_socket.send(b"yes" if added else b"no")
    except (ssl.SSLError, OSError):
        pass
    client_socket.close()

#TLS client
def create_tls_socket(server_ip, server_port, session):
    tcp_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    tcp_socket.settimeout(TLS_TIMEOUT)
    tcp_socket.connect((server_ip, server_port))
    return session["client_ctx"].wrap_socket(tcp_socket)

#returns their email, have they added me? or None
def ask_peer(server_ip, server_port, session):
    try:
        s_tcp_socket = create_tls_socket(server_ip, server_port, session)
        data = s_tcp_socket.recv(1024)
        email = email_from_peer(s_tcp_socket)
        s_tcp_socket.close()
        return email, data == b"yes"
    except (ssl.SSLError, OSError):
        return None
    
#contacts that are online, have a valid certificate and added me back
def online_contacts(session, my_contacts):
    my_emails = [c["email"] for c in my_contacts]
    online = []
    for ip, port in network.discover():
        answer = ask_peer(ip, port, session)
        if answer and answer[0] in my_emails and answer[1] and answer[0] not in online:
            online.append(answer[0])
    return online