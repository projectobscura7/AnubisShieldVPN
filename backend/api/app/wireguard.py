"""WireGuard key generation and utilities."""

import base64

from cryptography.hazmat.primitives.asymmetric import x25519


def generate_wg_keypair() -> tuple[str, str]:
    """Generate a WireGuard key pair (private_key, public_key).
    
    Returns:
        Tuple of (private_key_b64, public_key_b64) both as base64-encoded strings.
    """
    private_key = x25519.X25519PrivateKey.generate()
    public_key = private_key.public_key()

    private_key_bytes = private_key.private_bytes_raw()
    public_key_bytes = public_key.public_bytes_raw()

    private_key_b64 = base64.b64encode(private_key_bytes).decode('ascii')
    public_key_b64 = base64.b64encode(public_key_bytes).decode('ascii')

    return private_key_b64, public_key_b64


def get_public_key_from_private(private_key_b64: str) -> str:
    """Derive public key from private key.
    
    Args:
        private_key_b64: Base64-encoded private key
    
    Returns:
        Base64-encoded public key
    """
    private_key_bytes = base64.b64decode(private_key_b64)
    private_key = x25519.X25519PrivateKey.from_private_bytes(private_key_bytes)
    public_key_bytes = private_key.public_key().public_bytes_raw()
    return base64.b64encode(public_key_bytes).decode('ascii')
