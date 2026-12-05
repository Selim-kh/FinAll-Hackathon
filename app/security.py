import secrets

import bcrypt


def hash_secret(value: str) -> str:
    return bcrypt.hashpw(value.encode(), bcrypt.gensalt()).decode()


def verify_secret(value: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    try:
        return bcrypt.checkpw(value.encode(), hashed.encode())
    except ValueError:
        return False


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def new_otp() -> str:
    """Simulated OTP: 6 digits, shown on screen in demo mode."""
    return f"{secrets.randbelow(1_000_000):06d}"


def valid_pin(pin: str) -> bool:
    return pin.isdigit() and 4 <= len(pin) <= 6
