"""Zero-Trust RBAC, Windows DPAPI + PBKDF2 Envelope Key Management, and Hardware AES-256-GCM Vault Encryption."""

import base64
import ctypes
from ctypes import wintypes
import hashlib
import hmac
import json
import os
from pathlib import Path
from portable_layout import PORTABLE
import secrets
import sys
import time

try:
    from cryptography.exceptions import InvalidTag as _CryptoInvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM as _OpenSSLAESGCM
except ImportError:  # Portable embeddable Python fallback -> Windows CNG bcrypt.dll
    _CryptoInvalidTag = None
    _OpenSSLAESGCM = None


TEXT_PREFIX = "SLM1$"
BLOB_MAGIC = b"SLMB1"
AAD_TEXT = b"salmon:text:v1"
AAD_BLOB = b"salmon:blob:v1"
AAD_WRAP = b"salmon:keywrap:v1"
DPAPI_ENTROPY = b"SALMON-FOUNDRY-VAULT-V1"
PBKDF2_ITERATIONS = 600_000

ROLES = ("ADMIN", "ANALYST", "AUDITOR", "CONTRACTOR")

ROLE_PERMISSIONS = {
    "ADMIN": frozenset({
        "read:declassified",
        "read:classified",
        "lineage:read",
        "ingest",
        "verify",
        "actions:execute",
        "sql:declassified",
        "sql:classified",
        "export:declassified",
        "export:training",
        "pipelines:manage",
        "rbac:manage",
        "vault:manage",
    }),
    "ANALYST": frozenset({
        "read:declassified",
        "read:classified",
        "lineage:read",
        "ingest",
        "verify",
        "actions:execute",
        "sql:declassified",
        "sql:classified",
        "export:declassified",
        "export:training",
    }),
    "AUDITOR": frozenset({
        "read:declassified",
        "lineage:read",
        "sql:declassified",
        "export:declassified",
    }),
    "CONTRACTOR": frozenset({
        "read:declassified",
        "sql:declassified",
        "export:declassified",
    }),
}


class SecurityError(Exception):
    status = 403


class AuthError(SecurityError):
    status = 401


class AccessDeniedError(SecurityError):
    status = 403


class VaultLockedError(SecurityError):
    status = 423


class CipherTamperError(SecurityError):
    status = 400


# --- Windows Native DPAPI & CNG AES-256-GCM (Zero External Dependencies Fallback) ---

class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


class _BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.ULONG),
        ("dwInfoVersion", wintypes.ULONG),
        ("pbNonce", ctypes.c_void_p),
        ("cbNonce", wintypes.ULONG),
        ("pbAuthData", ctypes.c_void_p),
        ("cbAuthData", wintypes.ULONG),
        ("pbTag", ctypes.c_void_p),
        ("cbTag", wintypes.ULONG),
        ("pbMacContext", ctypes.c_void_p),
        ("cbMacContext", wintypes.ULONG),
        ("cbAAD", wintypes.ULONG),
        ("cbData", ctypes.c_ulonglong),
        ("dwFlags", wintypes.ULONG),
    ]


def _make_blob(raw_bytes):
    buf = ctypes.create_string_buffer(raw_bytes, len(raw_bytes))
    blob = _DATA_BLOB(len(raw_bytes), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    return blob, buf


def dpapi_Available():
    return sys.platform == "win32"


def dpapi_protect(plaintext: bytes, entropy: bytes = DPAPI_ENTROPY) -> bytes:
    if sys.platform != "win32":
        raise RuntimeError("Windows DPAPI недоступен на данной ОС.")
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB), wintypes.LPCWSTR, ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DATA_BLOB),
    ]
    crypt32.CryptProtectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    in_blob, _in_buf = _make_blob(plaintext)
    ent_blob, _ent_buf = _make_blob(entropy)
    out_blob = _DATA_BLOB()
    # CRYPTPROTECT_UI_FORBIDDEN = 0x1
    ok = crypt32.CryptProtectData(
        ctypes.byref(in_blob), "SalmonFoundryVaultKey", ctypes.byref(ent_blob),
        None, None, 0x1, ctypes.byref(out_blob),
    )
    if not ok:
        raise OSError("Не удалось запечатать мастер-ключ через Windows DPAPI.")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(out_blob.pbData, ctypes.c_void_p))


def dpapi_unprotect(sealed: bytes, entropy: bytes = DPAPI_ENTROPY) -> bytes:
    if sys.platform != "win32":
        raise RuntimeError("Windows DPAPI недоступен на данной ОС.")
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB), ctypes.c_void_p, ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DATA_BLOB),
    ]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    in_blob, _in_buf = _make_blob(sealed)
    ent_blob, _ent_buf = _make_blob(entropy)
    out_blob = _DATA_BLOB()
    ok = crypt32.CryptUnprotectData(
        ctypes.byref(in_blob), None, ctypes.byref(ent_blob),
        None, None, 0x1, ctypes.byref(out_blob),
    )
    if not ok:
        raise OSError("Не удалось распечатать мастер-ключ через Windows DPAPI (проверьте пользователя Windows).")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(out_blob.pbData, ctypes.c_void_p))


def _cng_aes_gcm(key: bytes, nonce: bytes, data: bytes, aad: bytes, *, encrypt: bool, tag_in: bytes = b""):
    """Hardware AES-256-GCM via Windows CNG (bcrypt.dll) without third-party wheels."""
    if sys.platform != "win32":
        raise RuntimeError("Требуется пакет cryptography для AES-256-GCM вне Windows.")
    bcrypt = ctypes.windll.bcrypt
    h_alg = ctypes.c_void_p()
    h_key = ctypes.c_void_p()
    status = bcrypt.BCryptOpenAlgorithmProvider(ctypes.byref(h_alg), ctypes.c_wchar_p("AES"), None, 0)
    if status != 0:
        raise OSError(f"BCryptOpenAlgorithmProvider failed: 0x{status & 0xFFFFFFFF:08x}")
    try:
        mode = ctypes.create_unicode_buffer("ChainingModeGCM")
        status = bcrypt.BCryptSetProperty(
            h_alg, ctypes.c_wchar_p("ChainingMode"), mode, ctypes.sizeof(mode), 0
        )
        if status != 0:
            raise OSError(f"BCryptSetProperty(GCM) failed: 0x{status & 0xFFFFFFFF:08x}")

        key_buf = (ctypes.c_ubyte * len(key)).from_buffer_copy(key)
        status = bcrypt.BCryptGenerateSymmetricKey(
            h_alg, ctypes.byref(h_key), None, 0, key_buf, len(key), 0
        )
        if status != 0:
            raise OSError(f"BCryptGenerateSymmetricKey failed: 0x{status & 0xFFFFFFFF:08x}")

        nonce_buf = (ctypes.c_ubyte * len(nonce)).from_buffer_copy(nonce)
        aad_buf = (ctypes.c_ubyte * len(aad)).from_buffer_copy(aad) if aad else None
        tag_buf = (ctypes.c_ubyte * 16).from_buffer_copy(tag_in if not encrypt else b"\x00" * 16)

        auth_info = _BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO()
        auth_info.cbSize = ctypes.sizeof(auth_info)
        auth_info.dwInfoVersion = 1
        auth_info.pbNonce = ctypes.addressof(nonce_buf)
        auth_info.cbNonce = len(nonce)
        auth_info.pbAuthData = ctypes.addressof(aad_buf) if aad_buf is not None else None
        auth_info.cbAuthData = len(aad)
        auth_info.pbTag = ctypes.addressof(tag_buf)
        auth_info.cbTag = 16

        in_len = len(data)
        in_buf = (ctypes.c_ubyte * max(1, in_len)).from_buffer_copy(data if in_len else b"\x00")
        out_buf = (ctypes.c_ubyte * max(1, in_len))()
        cb_result = wintypes.ULONG(0)
        in_ptr = in_buf if in_len else None
        out_ptr = out_buf if in_len else None

        if encrypt:
            status = bcrypt.BCryptEncrypt(
                h_key, in_ptr, in_len, ctypes.byref(auth_info),
                None, 0, out_ptr, in_len, ctypes.byref(cb_result), 0,
            )
            if status != 0:
                raise OSError(f"BCryptEncrypt failed: 0x{status & 0xFFFFFFFF:08x}")
            return bytes(out_buf)[:cb_result.value], bytes(tag_buf)

        status = bcrypt.BCryptDecrypt(
            h_key, in_ptr, in_len, ctypes.byref(auth_info),
            None, 0, out_ptr, in_len, ctypes.byref(cb_result), 0,
        )
        if status != 0:
            raise CipherTamperError("Ошибка аутентификации AES-256-GCM: данные повреждены или подменены.")
        return bytes(out_buf)[:cb_result.value]
    finally:
        if h_key.value:
            bcrypt.BCryptDestroyKey(h_key)
        if h_alg.value:
            bcrypt.BCryptCloseAlgorithmProvider(h_alg, 0)


def aes_gcm_encrypt(key: bytes, plaintext: bytes, aad: bytes = b"", *, force_cng: bool = False) -> tuple[bytes, bytes, bytes]:
    """Encrypt plaintext with AES-256-GCM; returns (nonce_12, tag_16, ciphertext)."""
    if len(key) != 32:
        raise ValueError("AES-256-GCM требует 32-байтовый ключ.")
    nonce = secrets.token_bytes(12)
    if _OpenSSLAESGCM is not None and not force_cng:
        ct_and_tag = _OpenSSLAESGCM(key).encrypt(nonce, plaintext, aad or None)
        return nonce, ct_and_tag[-16:], ct_and_tag[:-16]
    ciphertext, tag = _cng_aes_gcm(key, nonce, plaintext, aad, encrypt=True)
    return nonce, tag, ciphertext


def aes_gcm_decrypt(key: bytes, nonce: bytes, tag: bytes, ciphertext: bytes, aad: bytes = b"", *, force_cng: bool = False) -> bytes:
    """Authenticate and decrypt AES-256-GCM payload; raises CipherTamperError on tag mismatch."""
    if len(key) != 32 or len(nonce) != 12 or len(tag) != 16:
        raise CipherTamperError("Некорректный заголовок конверта AES-256-GCM.")
    if _OpenSSLAESGCM is not None and not force_cng:
        try:
            return _OpenSSLAESGCM(key).decrypt(nonce, ciphertext + tag, aad or None)
        except _CryptoInvalidTag as err:
            raise CipherTamperError("Ошибка аутентификации AES-256-GCM: данные повреждены или неверный ключ.") from err
    return _cng_aes_gcm(key, nonce, ciphertext, aad, encrypt=False, tag_in=tag)


def _derive_subkeys(master_dek: bytes) -> tuple[bytes, bytes]:
    enc_key = hmac.new(master_dek, b"salmon:aes256gcm:dek:v1", hashlib.sha256).digest()
    idx_key = hmac.new(master_dek, b"salmon:blind-index:ik:v1", hashlib.sha256).digest()
    return enc_key, idx_key


def _pbkdf2_kek(passphrase: str, salt: bytes, iterations: int = PBKDF2_ITERATIONS) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, iterations, dklen=32)


class VaultCrypto:
    """At-rest AES-256-GCM envelope encryption + HMAC blind indexing for SQLite & source_blobs."""

    def __init__(self, db_path: Path, *, passphrase: str | None = None):
        self.db_path = Path(db_path).resolve()
        self.key_path = Path(
            os.environ.get("REDACTOR_VAULT_KEY_FILE", f"{self.db_path}.vault.json")
        ).resolve()
        self._enc_key: bytes | None = None
        self._idx_key: bytes | None = None
        self._dek: bytes | None = None
        self.mode = "dpapi"
        self._bootstrap(passphrase if passphrase is not None else os.environ.get("REDACTOR_VAULT_PASSPHRASE"))

    @property
    def is_locked(self) -> bool:
        return self._enc_key is None or self._idx_key is None

    @property
    def backend(self) -> str:
        return "openssl-aes-256-gcm" if _OpenSSLAESGCM is not None else "windows-cng-aes-256-gcm"

    def _set_dek(self, dek: bytes):
        self._dek = dek
        self._enc_key, self._idx_key = _derive_subkeys(dek)

    def _bootstrap(self, passphrase: str | None):
        if str(self.db_path) == ":memory:":
            self._set_dek(secrets.token_bytes(32))
            self.mode = "ephemeral"
            return

        self.key_path.parent.mkdir(parents=True, exist_ok=True)
        if self.key_path.is_file():
            env = json.loads(self.key_path.read_text(encoding="utf-8"))
            self.mode = env.get("mode", "dpapi")
            if self.mode == "dpapi":
                sealed = base64.b64decode(env["sealedDek"])
                self._set_dek(dpapi_unprotect(sealed))
            elif self.mode == "passphrase":
                if passphrase:
                    self.unlock(passphrase)
            elif self.mode == "file":
                self._set_dek(base64.b64decode(env["rawDek"]))
            return

        dek = secrets.token_bytes(32)
        if passphrase:
            self._write_passphrase_envelope(dek, passphrase)
            self._set_dek(dek)
        elif dpapi_Available():
            sealed = dpapi_protect(dek)
            payload = {
                "version": 1,
                "cipher": "AES-256-GCM",
                "mode": "dpapi",
                "createdAt": time.time(),
                "sealedDek": base64.b64encode(sealed).decode("ascii"),
            }
            self.key_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            self.mode = "dpapi"
            self._set_dek(dek)
        else:
            payload = {
                "version": 1,
                "cipher": "AES-256-GCM",
                "mode": "file",
                "createdAt": time.time(),
                "rawDek": base64.b64encode(dek).decode("ascii"),
            }
            self.key_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            try:
                os.chmod(self.key_path, 0o600)
            except OSError:
                pass
            self.mode = "file"
            self._set_dek(dek)

    def _write_passphrase_envelope(self, dek: bytes, passphrase: str):
        if len(passphrase.strip()) < 8:
            raise ValueError("Парольная фраза хранилища должна содержать минимум 8 символов.")
        salt = secrets.token_bytes(16)
        kek = _pbkdf2_kek(passphrase, salt, PBKDF2_ITERATIONS)
        nonce, tag, wrapped = aes_gcm_encrypt(kek, dek, AAD_WRAP)
        payload = {
            "version": 1,
            "cipher": "AES-256-GCM",
            "mode": "passphrase",
            "kdf": "PBKDF2-HMAC-SHA256",
            "iterations": PBKDF2_ITERATIONS,
            "salt": base64.b64encode(salt).decode("ascii"),
            "nonce": base64.b64encode(nonce).decode("ascii"),
            "tag": base64.b64encode(tag).decode("ascii"),
            "wrappedDek": base64.b64encode(wrapped).decode("ascii"),
            "updatedAt": time.time(),
        }
        self.key_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        self.mode = "passphrase"

    def set_protection_mode(self, mode: str, passphrase: str = ""):
        """Rewrap the 256-bit DEK between Windows DPAPI and PBKDF2 Passphrase without re-encrypting blobs."""
        if self.is_locked or self._dek is None:
            raise VaultLockedError("Разблокируйте хранилище перед сменой режима защиты мастер-ключа.")
        if mode == "passphrase":
            self._write_passphrase_envelope(self._dek, passphrase)
        elif mode == "dpapi":
            if not dpapi_Available():
                raise ValueError("Windows DPAPI недоступен на данной ОС.")
            sealed = dpapi_protect(self._dek)
            payload = {
                "version": 1,
                "cipher": "AES-256-GCM",
                "mode": "dpapi",
                "updatedAt": time.time(),
                "sealedDek": base64.b64encode(sealed).decode("ascii"),
            }
            self.key_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            self.mode = "dpapi"
        else:
            raise ValueError("Допустимые режимы защиты ключа: 'dpapi' или 'passphrase'.")
        return self.status()

    def generate_rotated_keys(self) -> tuple[bytes, bytes, bytes]:
        """Generate a fresh 32-byte DEK and derived (enc_key, idx_key) without mutating disk yet."""
        new_dek = secrets.token_bytes(32)
        enc_key, idx_key = _derive_subkeys(new_dek)
        return new_dek, enc_key, idx_key

    def commit_rotated_keys(self, new_dek: bytes, passphrase: str = "") -> dict:
        """Persist rotated master DEK using the current envelope protection mode and switch active memory keys."""
        if self.mode == "passphrase":
            if not passphrase:
                raise AuthError("Для ротации ключа в режиме passphrase укажите парольную фразу.")
            self._write_passphrase_envelope(new_dek, passphrase)
        elif self.mode == "dpapi":
            if not dpapi_Available():
                raise ValueError("Windows DPAPI недоступен на данной ОС.")
            sealed = dpapi_protect(new_dek)
            payload = {
                "version": 1,
                "cipher": "AES-256-GCM",
                "mode": "dpapi",
                "updatedAt": time.time(),
                "sealedDek": base64.b64encode(sealed).decode("ascii"),
            }
            self.key_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        else:
            payload = {
                "version": 1,
                "cipher": "AES-256-GCM",
                "mode": "file",
                "updatedAt": time.time(),
                "rawDek": base64.b64encode(new_dek).decode("ascii"),
            }
            self.key_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            try:
                os.chmod(self.key_path, 0o600)
            except OSError:
                pass
        self._set_dek(new_dek)
        return self.status()

    def lock(self):
        """Wipe active DEK and subkeys from process memory; CLASSIFIED decryption becomes impossible until unlock()."""
        self._dek = None
        self._enc_key = None
        self._idx_key = None
        return self.status()

    def unlock(self, passphrase: str = ""):
        if not self.key_path.is_file():
            raise ValueError("Файл конверта мастер-ключа не найден.")
        env = json.loads(self.key_path.read_text(encoding="utf-8"))
        self.mode = env.get("mode", "dpapi")
        if self.mode == "dpapi":
            dek = dpapi_unprotect(base64.b64decode(env["sealedDek"]))
            self._set_dek(dek)
        elif self.mode == "passphrase":
            if not passphrase:
                raise AuthError("Введите парольную фразу для разблокировки хранилища.")
            salt = base64.b64decode(env["salt"])
            iters = int(env.get("iterations", PBKDF2_ITERATIONS))
            kek = _pbkdf2_kek(passphrase, salt, iters)
            try:
                dek = aes_gcm_decrypt(
                    kek,
                    base64.b64decode(env["nonce"]),
                    base64.b64decode(env["tag"]),
                    base64.b64decode(env["wrappedDek"]),
                    AAD_WRAP,
                )
            except CipherTamperError as err:
                raise AuthError("Неверная парольная фраза хранилища.") from err
            self._set_dek(dek)
        elif self.mode == "file":
            self._set_dek(base64.b64decode(env["rawDek"]))
        return self.status()

    def _require_unlocked(self):
        if self.is_locked:
            raise VaultLockedError("Хранилище запечатано (VAULT LOCKED). Разблокируйте мастер-ключ для доступа к CLASSIFIED данным.")

    def blind_index(self, normalized_key: str) -> str:
        self._require_unlocked()
        if normalized_key.startswith("hmac:"):
            return normalized_key
        digest = hmac.new(self._idx_key, normalized_key.encode("utf-8"), hashlib.sha256).hexdigest()
        return f"hmac:{digest}"

    def encrypt_text(self, text: str) -> str:
        if not text:
            return ""
        if text.startswith(TEXT_PREFIX):
            return text
        self._require_unlocked()
        nonce, tag, ct = aes_gcm_encrypt(self._enc_key, text.encode("utf-8"), AAD_TEXT)
        packed = base64.urlsafe_b64encode(nonce + tag + ct).decode("ascii")
        return f"{TEXT_PREFIX}{packed}"

    def decrypt_text(self, value: str | None) -> str:
        if not value:
            return ""
        if not isinstance(value, str) or not value.startswith(TEXT_PREFIX):
            return value
        self._require_unlocked()
        raw = base64.urlsafe_b64decode(value[len(TEXT_PREFIX):].encode("ascii"))
        if len(raw) < 28:
            raise CipherTamperError("Повреждённый шифротекст SLM1$.")
        pt = aes_gcm_decrypt(self._enc_key, raw[:12], raw[12:28], raw[28:], AAD_TEXT)
        return pt.decode("utf-8")

    def encrypt_blob(self, payload: bytes) -> bytes:
        if not payload:
            return b""
        if payload.startswith(BLOB_MAGIC):
            return payload
        self._require_unlocked()
        nonce, tag, ct = aes_gcm_encrypt(self._enc_key, bytes(payload), AAD_BLOB)
        return BLOB_MAGIC + nonce + tag + ct

    def decrypt_blob(self, payload: bytes | memoryview | None) -> bytes:
        if not payload:
            return b""
        raw = bytes(payload)
        if not raw.startswith(BLOB_MAGIC):
            return raw
        self._require_unlocked()
        header = len(BLOB_MAGIC)
        if len(raw) < header + 28:
            raise CipherTamperError("Повреждённый бинарный конверт SLMB1.")
        nonce = raw[header:header + 12]
        tag = raw[header + 12:header + 28]
        ct = raw[header + 28:]
        return aes_gcm_decrypt(self._enc_key, nonce, tag, ct, AAD_BLOB)

    def status(self) -> dict:
        return {
            "cipher": "AES-256-GCM",
            "backend": self.backend,
            "keyMode": self.mode,
            "locked": self.is_locked,
            "keyFile": self.key_path.name,
            "blindIndex": "HMAC-SHA256",
        }


# --- Zero-Trust Role-Based Access Control (RBAC) ---

EGRESS_MODES = ("STRICT_ALLOWLIST", "LOCAL_ONLY")


def init_security_schema(conn):
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS rbac_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            label TEXT NOT NULL,
            actor TEXT NOT NULL,
            role TEXT NOT NULL,
            token_hash TEXT NOT NULL UNIQUE,
            active INTEGER NOT NULL DEFAULT 1,
            created_at REAL NOT NULL,
            expires_at REAL,
            last_used_at REAL
        );

        CREATE TABLE IF NOT EXISTS security_settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_rbac_hash ON rbac_tokens(token_hash);
        """
    )
    fallback_role = "NONE" if os.environ.get("REDACTOR_SECURE_DEFAULTS") == "1" else "ADMIN"
    default_role = os.environ.get("REDACTOR_RBAC_DEFAULT_ROLE", fallback_role).strip().upper()
    if default_role not in (*ROLES, "NONE"):
        default_role = fallback_role
    conn.execute(
        "INSERT OR IGNORE INTO security_settings (key, value) VALUES ('anonymous_role', ?)",
        (default_role,),
    )
    default_egress = os.environ.get("REDACTOR_EGRESS_MODE", "STRICT_ALLOWLIST").strip().upper()
    if default_egress not in EGRESS_MODES:
        default_egress = "STRICT_ALLOWLIST"
    conn.execute(
        "INSERT OR IGNORE INTO security_settings (key, value) VALUES ('egress_mode', ?)",
        (default_egress,),
    )
    conn.commit()


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _is_loopback_target(url_or_host: str) -> bool:
    import ipaddress
    from urllib.parse import urlsplit
    raw = (url_or_host or "").strip()
    if not raw:
        return True
    host = urlsplit(raw).hostname if "://" in raw else raw
    host = (host or "").strip().lower().strip("[]")
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class RBACManager:
    """Manages API bearer tokens, anonymous localhost posture, egress policy, single-use tickets, and clearance."""

    def __init__(self, hub_instance):
        self.hub = hub_instance
        self._tickets: dict[str, tuple[dict, str, float]] = {}
        with self.hub.lock:
            init_security_schema(self.hub.conn)

    def get_egress_mode(self) -> str:
        if PORTABLE:
            return "LOCAL_ONLY"
        env_override = os.environ.get("REDACTOR_EGRESS_MODE", "").strip().upper()
        if env_override in EGRESS_MODES:
            return env_override
        with self.hub.lock:
            row = self.hub.conn.execute(
                "SELECT value FROM security_settings WHERE key = 'egress_mode'"
            ).fetchone()
            return row["value"] if row and row["value"] in EGRESS_MODES else "STRICT_ALLOWLIST"

    def set_egress_mode(self, mode: str, *, actor: str = "admin") -> dict:
        clean = (mode or "").strip().upper()
        if PORTABLE and clean != "LOCAL_ONLY":
            raise AccessDeniedError("Offline alpha requires LOCAL_ONLY")
        if clean not in EGRESS_MODES:
            raise ValueError(f"Допустимые режимы egress: {', '.join(EGRESS_MODES)}.")
        with self.hub.lock:
            self.hub.conn.execute(
                "INSERT INTO security_settings (key, value) VALUES ('egress_mode', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (clean,),
            )
            self.hub.conn.commit()
        self.hub.foundry.log_audit("EGRESS_SET_POLICY", f"egress_mode={clean}", actor=actor, clearance="CLASSIFIED")
        return {"egressMode": clean}

    def check_external_egress(self, channel: str, url_or_host: str, *, actor: str = "system") -> None:
        mode = self.get_egress_mode()
        if mode == "LOCAL_ONLY" and not _is_loopback_target(url_or_host):
            self.hub.foundry.log_audit(
                "EGRESS_BLOCKED", f"{channel}:{str(url_or_host)[:80]}", actor=actor, clearance="CLASSIFIED",
                details={"egressMode": mode, "channel": channel},
            )
            raise AccessDeniedError(
                f"Исходящий канал '{channel}' заблокирован глобальной политикой egress (LOCAL_ONLY)."
            )

    def create_download_ticket(self, principal: dict, target_path: str, *, ttl_sec: float = 60.0) -> dict:
        """Issue a short-lived single-use download ticket so bearer tokens never need to appear in URL query strings."""
        now = time.time()
        # Prune expired tickets
        self._tickets = {k: v for k, v in self._tickets.items() if v[2] > now}
        raw_ticket = "tkt_" + secrets.token_urlsafe(24)
        exp = now + max(5.0, min(300.0, float(ttl_sec)))
        self._tickets[_hash_token(raw_ticket)] = (dict(principal), target_path.strip(), exp)
        return {"ticket": raw_ticket, "target": target_path.strip(), "expiresAt": exp}

    def consume_download_ticket(self, raw_ticket: str, target_path: str) -> dict:
        now = time.time()
        th = _hash_token((raw_ticket or "").strip())
        entry = self._tickets.pop(th, None)
        if not entry:
            raise AuthError("Одноразовый тикет скачивания недействителен или уже использован.")
        principal, expected_target, expires_at = entry
        if expires_at <= now:
            raise AuthError("Срок действия тикета скачивания истёк.")
        if expected_target and not target_path.startswith(expected_target):
            raise AccessDeniedError("Тикет скачивания не соответствует запрашиваемому ресурсу.")
        return principal

    def get_anonymous_role(self) -> str:
        env_override = os.environ.get("REDACTOR_RBAC_DEFAULT_ROLE", "").strip().upper()
        if env_override in (*ROLES, "NONE"):
            return env_override
        with self.hub.lock:
            row = self.hub.conn.execute(
                "SELECT value FROM security_settings WHERE key = 'anonymous_role'"
            ).fetchone()
            return row["value"] if row else "ADMIN"

    def set_anonymous_role(self, role: str, *, actor: str = "admin") -> dict:
        clean = (role or "").strip().upper()
        if clean not in (*ROLES, "NONE"):
            raise ValueError(f"Допустимые роли по умолчанию: {', '.join((*ROLES, 'NONE'))}.")
        with self.hub.lock:
            self.hub.conn.execute(
                "INSERT INTO security_settings (key, value) VALUES ('anonymous_role', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (clean,),
            )
            self.hub.conn.commit()
        self.hub.foundry.log_audit("RBAC_SET_POLICY", f"anonymous_role={clean}", actor=actor, clearance="CLASSIFIED")
        return {"anonymousRole": clean}

    def create_token(self, label: str, role: str, *, actor_name: str = "", ttl_hours: float | None = None,
                     created_by: str = "admin") -> dict:
        clean_role = (role or "").strip().upper()
        if clean_role not in ROLES:
            raise ValueError(f"Неизвестная роль '{role}'. Допустимые роли: {', '.join(ROLES)}.")
        clean_label = (label or f"{clean_role} token").strip()[:80]
        clean_actor = (actor_name or clean_label).strip()[:64]
        raw_token = "slmn_" + secrets.token_urlsafe(24)
        token_hash = _hash_token(raw_token)
        now = time.time()
        expires_at = (now + float(ttl_hours) * 3600.0) if ttl_hours and float(ttl_hours) > 0 else None
        with self.hub.lock:
            cur = self.hub.conn.execute(
                """
                INSERT INTO rbac_tokens (label, actor, role, token_hash, active, created_at, expires_at)
                VALUES (?, ?, ?, ?, 1, ?, ?)
                """,
                (clean_label, clean_actor, clean_role, token_hash, now, expires_at),
            )
            token_id = cur.lastrowid
            self.hub.conn.commit()
        self.hub.foundry.log_audit(
            "RBAC_CREATE_TOKEN", f"token:{token_id}:{clean_role}", actor=created_by,
            clearance="CLASSIFIED", details={"label": clean_label, "actor": clean_actor, "role": clean_role},
        )
        return {
            "id": token_id,
            "label": clean_label,
            "actor": clean_actor,
            "role": clean_role,
            "token": raw_token,
            "maxClearance": "CLASSIFIED" if "read:classified" in ROLE_PERMISSIONS[clean_role] else "DECLASSIFIED",
            "expiresAt": expires_at,
        }

    def revoke_token(self, token_id: int, *, actor: str = "admin") -> dict:
        with self.hub.lock:
            cur = self.hub.conn.execute(
                "UPDATE rbac_tokens SET active = 0 WHERE id = ?", (int(token_id),)
            )
            self.hub.conn.commit()
            if cur.rowcount == 0:
                raise ValueError("Токен не найден.")
        self.hub.foundry.log_audit("RBAC_REVOKE_TOKEN", f"token:{token_id}", actor=actor, clearance="CLASSIFIED")
        return {"id": int(token_id), "active": False}

    def list_tokens(self) -> list[dict]:
        with self.hub.lock:
            rows = self.hub.conn.execute(
                "SELECT id, label, actor, role, active, created_at, expires_at, last_used_at "
                "FROM rbac_tokens ORDER BY id DESC"
            ).fetchall()
            return [
                {
                    "id": r["id"],
                    "label": r["label"],
                    "actor": r["actor"],
                    "role": r["role"],
                    "active": bool(r["active"]),
                    "maxClearance": "CLASSIFIED" if "read:classified" in ROLE_PERMISSIONS.get(r["role"], ()) else "DECLASSIFIED",
                    "createdAt": r["created_at"],
                    "expiresAt": r["expires_at"],
                    "lastUsedAt": r["last_used_at"],
                }
                for r in rows
            ]

    def resolve_principal(self, raw_token: str | None) -> dict:
        token = (raw_token or "").strip()
        if token:
            th = _hash_token(token)
            now = time.time()
            with self.hub.lock:
                row = self.hub.conn.execute(
                    "SELECT * FROM rbac_tokens WHERE token_hash = ?", (th,)
                ).fetchone()
                if not row or not row["active"]:
                    self.hub.foundry.log_audit("RBAC_AUTH_FAILED", "invalid_or_revoked_token")
                    raise AuthError("Недействительный или отозванный токен доступа RBAC.")
                if row["expires_at"] and row["expires_at"] <= now:
                    self.hub.foundry.log_audit("RBAC_AUTH_FAILED", f"expired_token:{row['id']}", actor=row["actor"])
                    raise AuthError("Срок действия токена доступа истёк.")
                self.hub.conn.execute(
                    "UPDATE rbac_tokens SET last_used_at = ? WHERE id = ?", (now, row["id"])
                )
                self.hub.conn.commit()
            role = row["role"]
            perms = ROLE_PERMISSIONS[role]
            return {
                "authenticated": True,
                "tokenId": row["id"],
                "actor": row["actor"],
                "role": role,
                "maxClearance": "CLASSIFIED" if "read:classified" in perms else "DECLASSIFIED",
                "permissions": sorted(perms),
            }

        anon_role = self.get_anonymous_role()
        if anon_role == "NONE":
            self.hub.foundry.log_audit("RBAC_AUTH_REQUIRED", "missing_token")
            raise AuthError("Требуется токен доступа X-Redactor-Token (включён строгий режим Zero-Trust).")
        perms = ROLE_PERMISSIONS[anon_role]
        return {
            "authenticated": False,
            "tokenId": None,
            "actor": f"local-{anon_role.lower()}",
            "role": anon_role,
            "maxClearance": "CLASSIFIED" if "read:classified" in perms else "DECLASSIFIED",
            "permissions": sorted(perms),
        }

    def authorize(self, raw_token: str | None, permission: str, *, wants_classified: bool = False,
                  target: str = "") -> dict:
        principal = self.resolve_principal(raw_token)
        perms = ROLE_PERMISSIONS.get(principal["role"], frozenset())
        if permission not in perms:
            self.hub.foundry.log_audit(
                "RBAC_DENIED",
                target or permission,
                actor=principal["actor"],
                clearance=principal["maxClearance"],
                details={"role": principal["role"], "requiredPermission": permission},
            )
            raise AccessDeniedError(
                f"Доступ запрещён для роли {principal['role']}: требуется разрешение '{permission}'."
            )
        if wants_classified and "read:classified" not in perms:
            self.hub.foundry.log_audit(
                "RBAC_DENIED",
                target or "clearance:CLASSIFIED",
                actor=principal["actor"],
                clearance="DECLASSIFIED",
                details={"role": principal["role"], "requiredPermission": "read:classified"},
            )
            raise AccessDeniedError(
                f"Роль {principal['role']} ограничена уровнем допуска DECLASSIFIED (доступ к RAW PII запрещён)."
            )
        return principal
