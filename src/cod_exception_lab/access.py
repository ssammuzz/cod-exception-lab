"""Who can use the API, and for what.

The keys are in the variable API_KEYS as ``name:role:hash``, separated by commas. Only the hash
is saved, so reading the settings does not give access. To make a key:

    python -m cod_exception_lab.access NAME ROLE
"""

import hashlib
import hmac
import secrets
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum


class Role(StrEnum):
    STORE = "store"  # Sends events, details and messages. It cannot read anything.
    REVIEWER = "reviewer"  # Reads orders, asks for reviews and decides.
    AUDITOR = "auditor"  # Reads who did what, and nothing else.


@dataclass(frozen=True, slots=True)
class User:
    name: str
    role: Role
    key_hash: str


def read_users(text: str) -> list[User]:
    users = []
    for entry in filter(None, (part.strip() for part in text.split(","))):
        name, role, key_hash = (*entry.split(":"), "", "")[:3]
        if not name or role not in list(Role) or len(key_hash) != 64:
            raise ValueError("API_KEYS must have entries like name:role:hash")
        users.append(User(name, Role(role), key_hash.lower()))
    return users


def find_user(users: Sequence[User], key: str) -> User | None:
    """Every key is compared, so the time does not say which one was close."""
    given = hash_key(key)
    found = [user for user in users if hmac.compare_digest(user.key_hash, given)]
    return found[0] if found else None


def hash_key(key: str) -> str:
    # The keys are long and random, so a slow hash for passwords is not needed.
    return hashlib.sha256(key.encode()).hexdigest()


def main() -> None:
    if len(sys.argv) != 3 or sys.argv[2] not in list(Role):
        sys.exit(f"Usage: python -m cod_exception_lab.access NAME {'|'.join(Role)}")
    key = secrets.token_urlsafe(32)
    print("Key, shown only once:", key)
    print("For API_KEYS:", f"{sys.argv[1]}:{sys.argv[2]}:{hash_key(key)}")


if __name__ == "__main__":
    main()
