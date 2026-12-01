"""TLS 1.3 for the server: creates the self-signed certificate once, builds the SSLContext."""
import logging
import ssl
from datetime import datetime, timedelta, timezone

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from config import (
    CERTS_DIR,
    TLS_CERTIFICATE_FILE,
    TLS_CERTIFICATE_VALID_DAYS,
    TLS_PRIVATE_KEY_FILE,
    TLS_SERVER_NAME,
)

log = logging.getLogger(__name__)


class TlsSetupError(Exception):
    """TLS files can't be used. The message says what to do."""


def ensure_certificate() -> None:
    """Create server.crt + server.key if both are missing. Never replaces an existing file."""
    has_cert, has_key = TLS_CERTIFICATE_FILE.exists(), TLS_PRIVATE_KEY_FILE.exists()
    if has_cert and has_key:
        return
    if has_cert or has_key:
        # Replacing only one would break every client that trusts the old certificate.
        raise TlsSetupError(
            f"{CERTS_DIR} has only one of {TLS_CERTIFICATE_FILE.name} / {TLS_PRIVATE_KEY_FILE.name}. "
            "Restore the missing file, or delete both to create new ones (then recopy server.crt to clients)."
        )

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, TLS_SERVER_NAME)])
    now = datetime.now(timezone.utc)
    public_key = key.public_key()
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(public_key)
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=TLS_CERTIFICATE_VALID_DAYS))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(TLS_SERVER_NAME)]), critical=False)
        # Self-signed and trusted directly by clients as their only CA.
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True, key_cert_sign=True, content_commitment=False,
                key_encipherment=False, data_encipherment=False, key_agreement=False,
                crl_sign=False, encipher_only=False, decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(public_key), critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(public_key), critical=False)
        .sign(key, hashes.SHA256())
    )

    CERTS_DIR.mkdir(parents=True, exist_ok=True)
    TLS_PRIVATE_KEY_FILE.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    TLS_CERTIFICATE_FILE.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    log.info("TLS_CERT_CREATED: %s (sent to clients in the device file) and %s (keep secret, never copy)",
             TLS_CERTIFICATE_FILE, TLS_PRIVATE_KEY_FILE)


def create_server_context() -> ssl.SSLContext:
    """Server context that only speaks TLS 1.3."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.maximum_version = ssl.TLSVersion.TLSv1_3
    context.load_cert_chain(TLS_CERTIFICATE_FILE, TLS_PRIVATE_KEY_FILE)
    # No session tickets: a client that closes without reading them can reset the
    # connection before the server reads the client's last message.
    context.num_tickets = 0
    return context
