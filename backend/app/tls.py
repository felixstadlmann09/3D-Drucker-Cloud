"""Eingebautes HTTPS: ein selbst erzeugtes Zertifikat (ECDSA P-256), damit Passwörter und Sitzungen nie im Klartext durchs Netz gehen."""
import datetime
import hashlib
import ipaddress
import os
import socket
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from . import config

VALID_DAYS = 397
RENEW_DAYS = 30


def _names() -> tuple[list[str], list[str]]:
    dns = {"localhost", "drucker-cloud", "drucker-cloud.local"}
    ips = {"127.0.0.1"}
    try:
        host = socket.gethostname()
        dns.add(host)
        ips.update(socket.gethostbyname_ex(host)[2])
    except OSError:
        pass
    for n in config.TLS_NAMES:  # eigene Namen oder Adressen des Servers, per TLS_NAMES eintragbar
        try:
            ipaddress.ip_address(n)
            ips.add(n)
        except ValueError:
            dns.add(n)
    return sorted(dns), sorted(ips)


def paths() -> tuple[Path, Path]:
    d = config.DATA_DIR / "tls"
    return d / "cert.pem", d / "key.pem"


def _needs_new(cert_path: Path, dns: list[str], ips: list[str]) -> bool:
    try:
        c = x509.load_pem_x509_certificate(cert_path.read_bytes())
        if c.not_valid_after_utc - datetime.datetime.now(datetime.timezone.utc) < datetime.timedelta(days=RENEW_DAYS):
            return True
        san = c.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        have = set(san.get_values_for_type(x509.DNSName)) | {str(i) for i in san.get_values_for_type(x509.IPAddress)}
        return not set(dns) | set(ips) <= have
    except Exception:
        return True


def ensure() -> tuple[str, str]:
    cert_p, key_p = paths()
    cert_p.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(cert_p.parent, 0o700)
    dns, ips = _names()
    if cert_p.exists() and key_p.exists() and not _needs_new(cert_p, dns, ips):
        return str(cert_p), str(key_p)
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Drucker-Cloud")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(minutes=5))
            .not_valid_after(now + datetime.timedelta(days=VALID_DAYS))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(n) for n in dns] + [x509.IPAddress(ipaddress.ip_address(i)) for i in ips]), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(key, hashes.SHA256()))
    fd = os.open(key_p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    cert_p.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return str(cert_p), str(key_p)


def fingerprint() -> str | None:
    """SHA-256-Fingerabdruck des Zertifikats, zum Vergleichen beim ersten Aufruf im Browser."""
    cert_p, _ = paths()
    try:
        c = x509.load_pem_x509_certificate(cert_p.read_bytes())
        h = hashlib.sha256(c.public_bytes(serialization.Encoding.DER)).hexdigest().upper()
        return ":".join(h[i:i + 2] for i in range(0, len(h), 2))
    except Exception:
        return None


def ensure_pg(folder: str, host: str = "postgres") -> None:
    """Zertifikat für die PostgreSQL-Verbindung (Cloud <-> Datenbank). Gilt auch als eigene Vertrauensstelle (CA) für die Cloud,
    die die Verbindung mit verify-full prüft: richtiger Server, verschlüsselt, nicht abhörbar."""
    d = Path(folder)
    d.mkdir(parents=True, exist_ok=True)
    crt, key = d / "server.crt", d / "server.key"
    if crt.exists() and key.exists():
        try:
            c = x509.load_pem_x509_certificate(crt.read_bytes())
            if c.not_valid_after_utc - datetime.datetime.now(datetime.timezone.utc) > datetime.timedelta(days=RENEW_DAYS):
                return
        except Exception:
            pass
    k = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, host)])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(minutes=5))
            .not_valid_after(now + datetime.timedelta(days=3650))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(host), x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .sign(k, hashes.SHA256()))
    key.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    key.chmod(0o640)  # der Datenbank-Container liest eine Kopie und setzt die Rechte selbst
    crt.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    crt.chmod(0o644)


if __name__ == "__main__":  # python -m app.tls /pgtls   (Start-Schritt der Datenbank, siehe docker-compose.yml)
    import sys
    ensure_pg(sys.argv[1] if len(sys.argv) > 1 else "/pgtls")
