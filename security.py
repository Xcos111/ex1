import base64
import hashlib
import hmac
import os

ALGORITHM = 'pbkdf2_sha256'
ITERATIONS = 260000
SALT_BYTES = 16


def hash_password(password, salt=None, iterations=ITERATIONS):
    salt = salt or os.urandom(SALT_BYTES)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, iterations)
    return '{}${}${}${}'.format(
        ALGORITHM,
        iterations,
        base64.b64encode(salt).decode('ascii'),
        base64.b64encode(digest).decode('ascii'),
    )


def is_hashed(stored):
    return bool(stored) and stored.startswith(ALGORITHM + '$')


def verify_password(password, stored):
    """Verify a password against a stored PBKDF2 hash or a legacy plaintext value."""
    if not stored:
        return False
    if not is_hashed(stored):
        return hmac.compare_digest(password, stored)
    try:
        _, iterations, salt_b64, digest_b64 = stored.split('$')
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
    except (ValueError, base64.binascii.Error):
        return False
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, int(iterations))
    return hmac.compare_digest(digest, expected)
