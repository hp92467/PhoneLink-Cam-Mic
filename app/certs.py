"""Self-signed local CA and TLS leaf certificate manager for LAN HTTPS."""

from __future__ import annotations

import datetime
import ipaddress
import ssl
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


def _utc_now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _generate_private_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _write_key(path: Path, key: rsa.RSAPrivateKey) -> None:
    path.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )


def _write_cert(path: Path, cert: x509.Certificate) -> None:
    path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))


def _load_or_create_ca(cert_dir: Path) -> tuple[x509.Certificate, rsa.RSAPrivateKey]:
    ca_cert_path = cert_dir / "ca.crt"
    ca_key_path = cert_dir / "ca.key"

    if ca_cert_path.exists() and ca_key_path.exists():
        try:
            cert = x509.load_pem_x509_certificate(ca_cert_path.read_bytes())
            key = serialization.load_pem_private_key(ca_key_path.read_bytes(), password=None)
            if cert.not_valid_after_utc > _utc_now() + datetime.timedelta(days=30):
                return cert, key  # type: ignore[return-value]
        except Exception:
            pass

    key = _generate_private_key()
    subject = issuer = x509.Name(
        [
            x509.NameAttribute(NameOID.COUNTRY_NAME, "CN"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "PhoneLink Local CA"),
            x509.NameAttribute(NameOID.COMMON_NAME, "PhoneLink Cam & Mic Local Root CA"),
        ]
    )
    now = _utc_now()
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=365 * 5))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(key.public_key()),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    _write_key(ca_key_path, key)
    _write_cert(ca_cert_path, cert)
    return cert, key


def _cert_covers_ips(cert_path: Path, expected_ips: set[str]) -> bool:
    if not cert_path.exists():
        return False
    try:
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
        if cert.not_valid_after_utc < _utc_now() + datetime.timedelta(days=15):
            return False
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        existing_ips = {str(ip) for ip in san.get_values_for_type(x509.IPAddress)}
        return expected_ips.issubset(existing_ips)
    except Exception:
        return False


def ensure_tls_certificates(cert_dir: Path, extra_ips: list[str]) -> dict[str, Path]:
    """Ensure local Root CA and leaf TLS certificate cover localhost and LAN IPs."""
    cert_dir.mkdir(parents=True, exist_ok=True)
    ca_cert, ca_key = _load_or_create_ca(cert_dir)

    ip_set: set[str] = {"127.0.0.1"}
    for raw_ip in extra_ips:
        try:
            addr = ipaddress.ip_address(raw_ip)
            ip_set.add(str(addr))
        except ValueError:
            continue

    server_cert_path = cert_dir / "server.crt"
    server_key_path = cert_dir / "server.key"
    ca_cert_path = cert_dir / "ca.crt"

    if not (server_key_path.exists() and _cert_covers_ips(server_cert_path, ip_set)):
        key = _generate_private_key()
        now = _utc_now()
        san_entries: list[x509.GeneralName] = [
            x509.DNSName("localhost"),
            x509.DNSName("phonelink.local"),
        ]
        for ip_str in sorted(ip_set):
            san_entries.append(x509.IPAddress(ipaddress.ip_address(ip_str)))
        san_entries.append(x509.IPAddress(ipaddress.IPv6Address("::1")))

        subject = x509.Name(
            [
                x509.NameAttribute(NameOID.COUNTRY_NAME, "CN"),
                x509.NameAttribute(NameOID.ORGANIZATION_NAME, "PhoneLink Local"),
                x509.NameAttribute(NameOID.COMMON_NAME, "PhoneLink Cam & Mic Server"),
            ]
        )
        # Keep leaf cert validity <= 365 days for iOS Safari TLS trust requirements.
        cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(ca_cert.subject)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=365))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(
                x509.KeyUsage(
                    digital_signature=True,
                    content_commitment=False,
                    key_encipherment=True,
                    data_encipherment=False,
                    key_agreement=False,
                    key_cert_sign=False,
                    crl_sign=False,
                    encipher_only=False,
                    decipher_only=False,
                ),
                critical=True,
            )
            .add_extension(
                x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),
                critical=False,
            )
            .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
            .add_extension(
                x509.SubjectKeyIdentifier.from_public_key(key.public_key()),
                critical=False,
            )
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
                critical=False,
            )
            .sign(ca_key, hashes.SHA256())
        )
        _write_key(server_key_path, key)
        _write_cert(server_cert_path, cert)

    return {
        "ca_cert": ca_cert_path,
        "server_cert": server_cert_path,
        "server_key": server_key_path,
    }


def create_server_ssl_context(cert_path: Path, key_path: Path) -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
    return ctx
