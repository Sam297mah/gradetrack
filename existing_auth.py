"""Opt-in server-side binding of approved verifiers to distinct synthetic roles."""
from dataclasses import dataclass
import hmac
import json
import os
import re

_MAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+", re.ASCII)


@dataclass(frozen=True, repr=False)
class Binding:
    login: str
    verifier: str
    actor: str
    role: str


class ExistingAuth:
    def __init__(self, prefix, slots, verifier_format, *, actor_field='email', normalizer=None, login_pattern=_MAIL):
        mode = os.environ.get(f"{prefix}_AUTH_MODE", "demo")
        raw = os.environ.get(f"{prefix}_EXISTING_AUTH_JSON", "")
        self.active = mode == "existing"
        self._actor_field = actor_field
        self._normalize = normalizer or (lambda login: login.strip().casefold())
        self._by_login = {}
        self._by_actor = {}
        self._canonical = b""
        deny = RuntimeError("Invalid existing-account binding configuration.")
        if mode not in {"demo", "existing"} or (not self.active and raw):
            raise deny
        if not self.active:
            return
        if not raw or len(raw) > 8192:
            raise deny

        def strict_pairs(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise deny
                result[key] = value
            return result

        try:
            config = json.loads(raw, object_pairs_hook=strict_pairs)
        except (ValueError, RuntimeError, RecursionError):
            raise deny from None
        if not isinstance(config, dict) or not config or config.keys() - slots.keys():
            raise deny
        actor_names = set(actor for actor, _ in slots.values())
        for slot, record in config.items():
            if not isinstance(record, dict) or record.keys() != {"login", "verifier"}:
                raise deny
            login, verifier = record["login"], record["verifier"]
            if not isinstance(login, str) or not isinstance(verifier, str):
                raise deny
            login = self._normalize(login)
            try:
                valid_verifier = len(verifier) <= 240 and verifier_format(verifier)
            except (ValueError, TypeError, OverflowError):
                valid_verifier = False
            if (not 3 <= len(login) <= 254 or not login_pattern.fullmatch(login) or not valid_verifier
                or login in actor_names or login in self._by_login):
                raise deny
            actor, role = slots[slot]
            binding = Binding(login, verifier, actor, role)
            self._by_login[login] = self._by_actor[actor] = binding
        self._canonical = json.dumps(config, sort_keys=True, ensure_ascii=True).encode("ascii")

    def resolve(self, login, password, verifier):
        item = self._by_login.get(self._normalize(login))
        candidate = item or next(iter(self._by_login.values()), None)
        if candidate is None:
            return None
        try:
            return item if verifier(password, candidate.verifier) else None
        except (ValueError, TypeError, OverflowError):
            return None

    def scope(self, signing_secret):
        if not self.active:
            return None
        return hmac.digest(signing_secret.encode(), b"approved-demo-auth-v1\0" + self._canonical, "sha256").hex()

    def permits(self, user):
        item = self._by_actor.get(getattr(user, self._actor_field) if user else None)
        return bool(item and item.role == user.role)

    @property
    def actor_roles(self):
        return {a: item.role for a, item in self._by_actor.items()}

import bcrypt
from werkzeug.security import check_password_hash


def native_format(verifier):
    if re.fullmatch(r"\$2[aby]\$(0[4-9]|1[0-5])\$[./A-Za-z0-9]{53}", verifier):
        return True
    a = re.fullmatch(r"pbkdf2:sha256:([0-9]{5,7})\$[A-Za-z0-9]{6,32}\$[a-f0-9]{64}", verifier)
    if a:
        return 100000 <= int(a[1]) <= 2000000
    a = re.fullmatch(r"scrypt:([0-9]{4,5}):8:1\$[A-Za-z0-9]{6,32}\$[a-f0-9]{128}", verifier)
    return bool(a and int(a[1]) in (8192, 16384, 32768, 65536))


def verify_native(value, verifier):
    if verifier.startswith(("$2y$", "$2b$", "$2a$")):
        return len(value.encode()) <= 72 and bcrypt.checkpw(value.encode(), verifier.encode())
    return check_password_hash(verifier, value)


existing = ExistingAuth("GRADETRACK", {
    "admin": ("demo_admin", "admin"),
    "teacher": ("demo_teacher", "teacher"),
    "student": ("demo_student", "student"),
    "student2": ("demo_student2", "student"),
    "student3": ("demo_student3", "student"),
    "student4": ("demo_student4", "student"),
}, native_format, actor_field="username", normalizer=str.strip, login_pattern=re.compile(r"[A-Za-z0-9_]{3,50}"))
