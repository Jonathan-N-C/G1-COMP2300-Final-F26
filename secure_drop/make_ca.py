#creates the test CA once: a private key and a self-signed CA certificate
#same as the "CA Certificate" part of the turorial but in python
import os
import datetime
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa

CA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "ca")
os.makedirs(CA_DIR, exist_ok=True)

#1. CA private key
ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

#2. CA certificate, signed by itself
name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "SecureDrop CA")])
now = datetime.datetime.now(datetime.timezone.utc)
ca_cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(ca_key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now).not_valid_after(now + datetime.timedelta(days=3650)).add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True).sign(ca_key, hashes.SHA256()))

#save the private key (secret, gitignored) and the certificate
key_path = os.path.join(CA_DIR, "ca_key.pem")
with open(key_path, "wb") as f:
    f.write(ca_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
os.chmod(key_path, 0o600)

with open(os.path.join(CA_DIR, "ca.crt"), "wb") as f:
    f.write(ca_cert.public_bytes(serialization.Encoding.PEM))

print("CA created in", CA_DIR)