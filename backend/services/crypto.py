"""
Encrypting API keys before they touch the database.

The encryption key is never stored. It is derived at runtime from this
machine, so a copied database file cannot be decrypted somewhere else.

Scope, stated honestly: this protects against the realistic leak -- a
backup, a synced folder, a shared notebook, a screenshot of the DB. It does
NOT protect against malware already running as this user, because that
could derive the same key. It is obfuscation with a real threat model, not
a vault.
"""

import base64
import getpass
import platform
import uuid

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

# Fixed application salt. Not a secret -- it only separates our derived key
# from anything else that might hash the same machine facts.
_SALT = b"kitab-local-key-v1"

_fernet: Fernet | None = None


def _machine_id() -> str:
    """A string that stays the same on this machine and differs on others."""
    parts = [platform.node(), platform.system()]

    try:
        parts.append(getpass.getuser())
    except Exception:
        pass

    # MAC address of one interface; stable enough in practice
    parts.append(str(uuid.getnode()))

    # Windows has a proper machine GUID, which is far more stable than the above
    if platform.system() == "Windows":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Cryptography",
                0,
                winreg.KEY_READ | winreg.KEY_WOW64_64KEY,
            ) as key:
                parts.append(winreg.QueryValueEx(key, "MachineGuid")[0])
        except Exception:
            pass

    return "|".join(parts)


def _get_fernet() -> Fernet:
    global _fernet
    if _fernet is None:
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=_SALT,
            iterations=200_000,
        )
        raw = kdf.derive(_machine_id().encode("utf-8"))
        _fernet = Fernet(base64.urlsafe_b64encode(raw))
    return _fernet


def encrypt(plaintext: str) -> str:
    """Plain API key -> storable ciphertext."""
    if not plaintext:
        return ""
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt(ciphertext: str) -> str | None:
    """
    Ciphertext -> plain API key.

    Returns None when the value cannot be decrypted -- normally because the
    database was created on a different machine. Callers should treat that
    as "no key configured" and ask the user to enter it again, rather than
    crashing.
    """
    if not ciphertext:
        return None
    try:
        return _get_fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None


def mask(plaintext: str | None) -> str:
    """
    A safe preview for the UI: enough to recognise the key, useless to a thief.

        nvapi-wG7VPKSVjHp1...Eob  ->  nvapi...jEob
    """
    if not plaintext:
        return ""
    if len(plaintext) <= 8:
        return "*" * len(plaintext)
    return f"{plaintext[:5]}{'*' * 6}{plaintext[-4:]}"
