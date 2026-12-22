#!/usr/bin/env python3
"""Standalone Zero-Dependency Windows Sync Daemon CLI (`clients/platform_sync/platform_sync.py`).

Pure Python 3.12 stdlib ONLY (`0` `src/` imports, `0` third-party pip packages, `0` brand literals).
Supports both disjoint planes via `--mode demand | supply` with hard on-disk plane-lock enforcement
(`.platform-sync-plane.json`, Exit 20 on mismatch), 64-bit Windows CNG RSA-3072 RFC 7523
client-assertion signing via `ncrypt.dll`, local `sqlite3` watermark deduplication, direct Azure
Blob SAS block uploads, and NTFS reparse/ADS/DOS/fd-pinned TOCTOU hygiene.
"""

from __future__ import annotations

import argparse
import base64
import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET

PLANE_LOCK_FILENAME = ".platform-sync-plane.json"
WATERMARK_DB_FILENAME = ".platform-sync-state.sqlite3"
PLANE_MISMATCH_EXIT_CODE = 20
MAX_FILE_BYTES = 250 * 1024 * 1024  # 250 MiB ceiling
DEMAND_STREAM_MAX_BYTES = 25 * 1024 * 1024  # 25 MiB inline stream threshold
DEFAULT_SAS_BLOCK_BYTES = 4 * 1024 * 1024  # 4 MiB Azure Blob block size
MAX_PREFLIGHT_BATCH_SIZE = 200
DEBOUNCE_QUIET_SECONDS = 2
CSRF_HEADER_VALUE = "QuotationWorkbench"

NCRYPT_PROV_HANDLE = ctypes.c_void_p
NCRYPT_KEY_HANDLE = ctypes.c_void_p
NCRYPT_HANDLE = ctypes.c_void_p
SECURITY_STATUS = ctypes.c_long

_RESERVED_DOS_NAMES: frozenset[str] = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)
_IGNORED_PREFIXES = ("~$", "._")
_IGNORED_SUFFIXES = (".tmp", ".part", ".crdownload")
_IGNORED_EXACT = frozenset(
    {
        "thumbs.db",
        "desktop.ini",
        ".ds_store",
        PLANE_LOCK_FILENAME.lower(),
        WATERMARK_DB_FILENAME.lower(),
        f"{WATERMARK_DB_FILENAME.lower()}-wal",
        f"{WATERMARK_DB_FILENAME.lower()}-shm",
        f"{WATERMARK_DB_FILENAME.lower()}-journal",
    }
)
_FILE_ATTRIBUTE_REPARSE_POINT = 0x0400
_SAFE_SEGMENT_RE = re.compile(r"^[^<>:\"/\\|?*\x00-\x1f]+$")


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _infer_mime_type(relative_path: str) -> str:
    low = relative_path.lower()
    if low.endswith(".pdf"):
        return "application/pdf"
    if low.endswith(".docx"):
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if low.endswith(".xlsx"):
        return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    if low.endswith(".msg"):
        return "application/vnd.ms-outlook"
    if low.endswith(".eml"):
        return "message/rfc822"
    guessed, _ = mimetypes.guess_type(relative_path)
    return guessed or "application/octet-stream"


def is_windows_reparse_point(path: Path) -> bool:
    """Detects NTFS symlinks, junctions, and reparse points without following them."""
    try:
        st = os.lstat(path)
    except OSError:
        return True
    if stat.S_ISLNK(st.st_mode):
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & _FILE_ATTRIBUTE_REPARSE_POINT)


def validate_safe_relative_path(root_dir: Path, file_path: Path) -> str | None:
    """Validates NTFS/POSIX path hygiene (no ADS, no DOS reserved names, no traversal, no reparse)."""
    try:
        rel = file_path.relative_to(root_dir)
    except ValueError:
        return None
    parts = rel.parts
    if not parts:
        return None
    cur = root_dir
    for seg in parts:
        if seg in ("", ".", ".."):
            return None
        if ":" in seg:  # NTFS Alternate Data Stream (ADS) forbidden
            return None
        if not _SAFE_SEGMENT_RE.match(seg):
            return None
        stem_upper = seg.split(".", 1)[0].strip().upper()
        if stem_upper in _RESERVED_DOS_NAMES:
            return None
        cur = cur / seg
        if is_windows_reparse_point(cur):
            return None
    leaf_low = parts[-1].lower()
    if (
        leaf_low in _IGNORED_EXACT
        or any(leaf_low.startswith(p) for p in _IGNORED_PREFIXES)
        or any(leaf_low.endswith(s) for s in _IGNORED_SUFFIXES)
    ):
        return None
    return "/".join(parts)


@dataclass(frozen=True, slots=True)
class PinnedFileCandidate:
    relative_path: str
    sha256_hex: str
    byte_size: int
    mtime_ns: int


def hash_file_fd_pinned(
    file_path: Path,
    relative_path: str,
    *,
    quiet_seconds: int = 0,
) -> PinnedFileCandidate | None:
    """Opens a regular file via fd-pinned `os.open`, checks quiet-window debounce & computes SHA-256."""
    if is_windows_reparse_point(file_path):
        return None
    open_flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(str(file_path), open_flags)
    try:
        st_before = os.fstat(fd)
        if not stat.S_ISREG(st_before.st_mode):
            return None
        if st_before.st_size <= 0 or st_before.st_size > MAX_FILE_BYTES:
            return None
        if quiet_seconds > 0:
            age = time.time() - st_before.st_mtime
            if age < quiet_seconds:
                return None
        hasher = hashlib.sha256()
        total = 0
        while True:
            chunk = os.read(fd, 1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_FILE_BYTES:
                return None
            hasher.update(chunk)
        st_after = os.fstat(fd)
        if st_after.st_size != total or st_after.st_mtime_ns != st_before.st_mtime_ns:
            return None  # TOCTOU mutation detected during read
        return PinnedFileCandidate(
            relative_path=relative_path,
            sha256_hex=hasher.hexdigest(),
            byte_size=total,
            mtime_ns=st_after.st_mtime_ns,
        )
    finally:
        os.close(fd)


def read_file_bytes_verified(file_path: Path, expected: PinnedFileCandidate) -> bytes:
    """Reads bytes via fd-pinned `os.open` and verifies byte_size + SHA-256 against preflight pin."""
    if is_windows_reparse_point(file_path):
        raise RuntimeError(f"REPARSE_POINT_DETECTED:{expected.relative_path}")
    open_flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(str(file_path), open_flags)
    try:
        st_before = os.fstat(fd)
        if not stat.S_ISREG(st_before.st_mode):
            raise RuntimeError(f"NON_REGULAR_FILE:{expected.relative_path}")
        chunks: list[bytes] = []
        hasher = hashlib.sha256()
        total = 0
        while True:
            buf = os.read(fd, 1024 * 1024)
            if not buf:
                break
            total += len(buf)
            if total > MAX_FILE_BYTES:
                raise RuntimeError(f"FILE_EXCEEDS_250MIB:{expected.relative_path}")
            hasher.update(buf)
            chunks.append(buf)
        if total != expected.byte_size or hasher.hexdigest() != expected.sha256_hex:
            raise RuntimeError(f"TOCTOU_CONTENT_DRIFT:{expected.relative_path}")
        return b"".join(chunks)
    finally:
        os.close(fd)


def enforce_or_initialize_plane_lock(
    root_dir: Path,
    mode: str,
    *,
    allow_init: bool = False,
) -> dict[str, object]:
    """Enforces `.platform-sync-plane.json` plane exclusivity; raises SystemExit(20) on mismatch."""
    lock_path = root_dir / PLANE_LOCK_FILENAME
    norm_mode = mode.strip().lower()
    if norm_mode not in ("demand", "supply"):
        raise ValueError(f"Unsupported sync mode '{mode}'. Expected 'demand' or 'supply'.")
    if not lock_path.exists():
        if not allow_init:
            print(
                f"ERROR: Missing {PLANE_LOCK_FILENAME} in {root_dir}. Run once with --init-plane-lock --mode {norm_mode}.",
                file=sys.stderr,
            )
            raise SystemExit(PLANE_MISMATCH_EXIT_CODE)
        payload: dict[str, object] = {
            "schema_version": 1,
            "sync_mode": norm_mode,
            "initialized_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        lock_path.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        return payload
    try:
        existing = json.loads(lock_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"ERROR: Corrupt {PLANE_LOCK_FILENAME}: {exc}", file=sys.stderr)
        raise SystemExit(PLANE_MISMATCH_EXIT_CODE) from exc
    locked_mode = str(existing.get("sync_mode") or "").strip().lower()
    if locked_mode != norm_mode:
        print(
            f"PLANE_LOCK_MISMATCH: Folder '{root_dir}' is locked to '{locked_mode}', refusing '--mode {norm_mode}' (Exit {PLANE_MISMATCH_EXIT_CODE}).",
            file=sys.stderr,
        )
        raise SystemExit(PLANE_MISMATCH_EXIT_CODE)
    return existing


def _bind_ncrypt_signatures(ncrypt: object) -> None:
    """Declares explicit 64-bit Windows `argtypes`/`restype` on `ncrypt.dll` functions."""
    open_prov = getattr(ncrypt, "NCryptOpenStorageProvider")
    open_prov.argtypes = [
        ctypes.POINTER(NCRYPT_PROV_HANDLE),
        wintypes.LPCWSTR,
        wintypes.DWORD,
    ]
    open_prov.restype = SECURITY_STATUS

    open_key = getattr(ncrypt, "NCryptOpenKey")
    open_key.argtypes = [
        NCRYPT_PROV_HANDLE,
        ctypes.POINTER(NCRYPT_KEY_HANDLE),
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
    ]
    open_key.restype = SECURITY_STATUS

    sign_hash = getattr(ncrypt, "NCryptSignHash")
    sign_hash.argtypes = [
        NCRYPT_KEY_HANDLE,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        wintypes.DWORD,
    ]
    sign_hash.restype = SECURITY_STATUS

    free_obj = getattr(ncrypt, "NCryptFreeObject")
    free_obj.argtypes = [NCRYPT_HANDLE]
    free_obj.restype = SECURITY_STATUS


def sign_sha256_with_windows_cng(
    key_name: str,
    digest_bytes: bytes,
    *,
    use_pss: bool = False,
) -> bytes:
    """Signs a 32-byte SHA-256 digest using a non-exportable 64-bit Windows CNG RSA-3072 key (`ncrypt.dll`)."""
    if sys.platform != "win32":
        raise RuntimeError("WINDOWS_CNG_REQUIRED: ncrypt.dll hardware/KSP signing requires Windows.")
    if len(digest_bytes) != 32:
        raise ValueError("Expected 32-byte SHA-256 digest.")

    ncrypt = ctypes.WinDLL("ncrypt.dll")
    _bind_ncrypt_signatures(ncrypt)

    h_prov = NCRYPT_PROV_HANDLE()
    h_key = NCRYPT_KEY_HANDLE()
    status = ncrypt.NCryptOpenStorageProvider(
        ctypes.byref(h_prov),
        "Microsoft Software Key Storage Provider",
        0,
    )
    if status != 0:
        raise RuntimeError(f"NCryptOpenStorageProvider failed: 0x{status & 0xFFFFFFFF:08X}")
    try:
        # NCRYPT_MACHINE_KEY_FLAG = 0x20 (gMSA machine store), fallback to user store (0)
        status = ncrypt.NCryptOpenKey(h_prov, ctypes.byref(h_key), key_name, 0, 0x20)
        if status != 0:
            status = ncrypt.NCryptOpenKey(h_prov, ctypes.byref(h_key), key_name, 0, 0)
        if status != 0:
            raise RuntimeError(f"NCryptOpenKey('{key_name}') failed: 0x{status & 0xFFFFFFFF:08X}")
        try:
            class _Pkcs1Padding(ctypes.Structure):
                _fields_ = [("pszAlgId", wintypes.LPCWSTR)]

            class _PssPadding(ctypes.Structure):
                _fields_ = [("pszAlgId", wintypes.LPCWSTR), ("cbSalt", wintypes.DWORD)]

            if use_pss:
                pad_struct: ctypes.Structure = _PssPadding("SHA256", 32)
                pad_flag = 0x00000008  # BCRYPT_PAD_PSS
            else:
                pad_struct = _Pkcs1Padding("SHA256")
                pad_flag = 0x00000002  # BCRYPT_PAD_PKCS1

            digest_buf = (ctypes.c_ubyte * len(digest_bytes)).from_buffer_copy(digest_bytes)
            cb_result = wintypes.DWORD(0)
            status = ncrypt.NCryptSignHash(
                h_key,
                ctypes.cast(ctypes.byref(pad_struct), ctypes.c_void_p),
                ctypes.cast(digest_buf, ctypes.c_void_p),
                wintypes.DWORD(len(digest_bytes)),
                None,
                wintypes.DWORD(0),
                ctypes.byref(cb_result),
                wintypes.DWORD(pad_flag),
            )
            if status != 0 or cb_result.value <= 0:
                raise RuntimeError(f"NCryptSignHash(size) failed: 0x{status & 0xFFFFFFFF:08X}")
            sig_buf = (ctypes.c_ubyte * cb_result.value)()
            status = ncrypt.NCryptSignHash(
                h_key,
                ctypes.cast(ctypes.byref(pad_struct), ctypes.c_void_p),
                ctypes.cast(digest_buf, ctypes.c_void_p),
                wintypes.DWORD(len(digest_bytes)),
                ctypes.cast(sig_buf, ctypes.c_void_p),
                cb_result,
                ctypes.byref(cb_result),
                wintypes.DWORD(pad_flag),
            )
            if status != 0:
                raise RuntimeError(f"NCryptSignHash(sign) failed: 0x{status & 0xFFFFFFFF:08X}")
            return bytes(sig_buf[: cb_result.value])
        finally:
            ncrypt.NCryptFreeObject(h_key)
    finally:
        ncrypt.NCryptFreeObject(h_prov)


def build_rfc7523_client_assertion(
    *,
    entra_tenant_id: str,
    client_id: str,
    cert_x5t_s256_b64url: str,
    cng_key_name: str,
    alg: str = "RS256",
    token_endpoint_override: str | None = None,
) -> str:
    """Constructs a signed RFC 7523 JWT client assertion using Windows CNG."""
    now = int(time.time())
    aud_url = (
        token_endpoint_override.strip()
        if (token_endpoint_override and token_endpoint_override.strip())
        else f"https://login.microsoftonline.com/{entra_tenant_id}/oauth2/v2.0/token"
    )
    header = {"alg": alg, "typ": "JWT", "x5t#S256": cert_x5t_s256_b64url}
    claims = {
        "aud": aud_url,
        "iss": client_id,
        "sub": client_id,
        "jti": str(uuid.uuid4()),
        "nbf": now - 10,
        "exp": now + 300,
    }
    signing_input = (
        f"{_b64url(json.dumps(header, separators=(',', ':'), sort_keys=True).encode('utf-8'))}."
        f"{_b64url(json.dumps(claims, separators=(',', ':'), sort_keys=True).encode('utf-8'))}"
    )
    digest = hashlib.sha256(signing_input.encode("ascii")).digest()
    sig = sign_sha256_with_windows_cng(cng_key_name, digest, use_pss=(alg == "PS256"))
    return f"{signing_input}.{_b64url(sig)}"


def acquire_entra_client_credentials_token(
    *,
    entra_tenant_id: str,
    client_id: str,
    cert_x5t_s256_b64url: str,
    cng_key_name: str,
    scope: str | None = None,
    token_endpoint_override: str | None = None,
    timeout_seconds: int = 30,
) -> str:
    """Exchanges a CNG-signed RFC 7523 JWT client assertion for an Entra v2.0 OAuth2 Bearer token."""
    token_url = (
        token_endpoint_override.strip()
        if (token_endpoint_override and token_endpoint_override.strip())
        else f"https://login.microsoftonline.com/{entra_tenant_id}/oauth2/v2.0/token"
    )
    eff_scope = (
        scope.strip()
        if (scope and scope.strip())
        else f"api://{client_id}/.default"
    )
    assertion = build_rfc7523_client_assertion(
        entra_tenant_id=entra_tenant_id,
        client_id=client_id,
        cert_x5t_s256_b64url=cert_x5t_s256_b64url,
        cng_key_name=cng_key_name,
        token_endpoint_override=token_url,
    )
    form_body = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "scope": eff_scope,
            "grant_type": "client_credentials",
            "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
            "client_assertion": assertion,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        token_url,
        data=form_body,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            doc = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"OAUTH2_TOKEN_EXCHANGE_HTTP_{exc.code}:{err_body[:300]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"OAUTH2_TOKEN_EXCHANGE_NETWORK_ERROR:{exc.reason}") from exc
    access_token = str(doc.get("access_token") or "").strip()
    if not access_token:
        raise RuntimeError("OAUTH2_TOKEN_EXCHANGE_EMPTY_ACCESS_TOKEN")
    return access_token


class LocalWatermarkStore:
    """Local `sqlite3` state store tracking uploaded `(relative_path, sha256_hex)` watermarks & DLQ items."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._conn = sqlite3.connect(str(db_path))
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS synced_file_watermarks (
                sync_mode        TEXT NOT NULL,
                relative_path    TEXT NOT NULL,
                sha256_hex       TEXT NOT NULL,
                byte_size        INTEGER NOT NULL,
                mtime_ns         INTEGER NOT NULL,
                synced_at_utc    TEXT NOT NULL,
                remote_receipt   TEXT NOT NULL DEFAULT '{}',
                PRIMARY KEY (sync_mode, relative_path, sha256_hex)
            )
            """
        )
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS local_dead_letters (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                sync_mode        TEXT NOT NULL,
                relative_path    TEXT NOT NULL,
                sha256_hex       TEXT NOT NULL,
                error_code       TEXT NOT NULL,
                error_detail     TEXT NOT NULL,
                recorded_at_utc  TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def is_synced(self, mode: str, cand: PinnedFileCandidate) -> bool:
        cur = self._conn.execute(
            """
            SELECT 1
              FROM synced_file_watermarks
             WHERE sync_mode = ? AND relative_path = ? AND sha256_hex = ?
             LIMIT 1
            """,
            (mode, cand.relative_path, cand.sha256_hex),
        )
        return cur.fetchone() is not None

    def mark_synced(
        self,
        mode: str,
        cand: PinnedFileCandidate,
        receipt: dict[str, object] | None = None,
    ) -> None:
        now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self._conn.execute(
            """
            INSERT OR REPLACE INTO synced_file_watermarks (
                sync_mode, relative_path, sha256_hex, byte_size,
                mtime_ns, synced_at_utc, remote_receipt
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                mode,
                cand.relative_path,
                cand.sha256_hex,
                cand.byte_size,
                cand.mtime_ns,
                now_iso,
                json.dumps(receipt or {}, sort_keys=True),
            ),
        )
        self._conn.commit()

    def record_dead_letter(
        self,
        mode: str,
        cand: PinnedFileCandidate,
        error_code: str,
        error_detail: str,
    ) -> None:
        now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self._conn.execute(
            """
            INSERT INTO local_dead_letters (
                sync_mode, relative_path, sha256_hex,
                error_code, error_detail, recorded_at_utc
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                mode,
                cand.relative_path,
                cand.sha256_hex,
                error_code[:96],
                error_detail[:1000],
                now_iso,
            ),
        )
        self._conn.commit()


def scan_watched_directory(
    root_dir: Path,
    *,
    quiet_seconds: int = DEBOUNCE_QUIET_SECONDS,
) -> list[PinnedFileCandidate]:
    """Recursively scans `root_dir` with NTFS reparse/ADS/DOS/TOCTOU hygiene."""
    candidates: list[PinnedFileCandidate] = []
    for dirpath, dirnames, filenames in os.walk(root_dir, followlinks=False):
        cur_dir = Path(dirpath)
        dirnames[:] = [d for d in sorted(dirnames) if not is_windows_reparse_point(cur_dir / d)]
        for fname in sorted(filenames):
            fpath = cur_dir / fname
            rel = validate_safe_relative_path(root_dir, fpath)
            if rel is None:
                continue
            try:
                cand = hash_file_fd_pinned(fpath, rel, quiet_seconds=quiet_seconds)
            except OSError as exc:
                # Locked by another process, deleted since the directory listing, or unreadable:
                # skip this file for now (it is picked up on a later run) and keep scanning.
                print(f"SKIP_UNREADABLE_FILE: {rel}: {type(exc).__name__}: {exc}", file=sys.stderr)
                continue
            if cand is not None:
                candidates.append(cand)
    return candidates


def resolve_mode_endpoints(base_url: str, mode: str) -> dict[str, str]:
    """Maps `--mode demand | supply` to strict write-only daemon endpoints."""
    base = base_url.rstrip("/")
    if mode == "demand":
        return {
            "preflight": f"{base}/api/v1/quotes/daemon-ingest/packets/preflight",
            "sas_mint": f"{base}/api/v1/quotes/daemon-ingest/packets/sas-mint",
            "stream": f"{base}/api/v1/quotes/daemon-ingest/packets/stream",
            "sas_commit": f"{base}/api/v1/quotes/daemon-ingest/packets/sas-commit",
        }
    return {
        "preflight": f"{base}/api/v1/supply/daemon-ingest/check-hashes",
        "sas_init": f"{base}/api/v1/supply/daemon-ingest/sas-init",
        "sas_commit": f"{base}/api/v1/supply/daemon-ingest/sas-commit",
    }


def _http_json_request(
    url: str,
    *,
    method: str = "POST",
    bearer_token: str | None = None,
    json_payload: dict[str, object] | None = None,
    raw_body: bytes | None = None,
    extra_headers: dict[str, str] | None = None,
    timeout_seconds: int = 120,
) -> dict[str, object]:
    hdrs: dict[str, str] = {
        "Accept": "application/json",
        "X-Requested-With": CSRF_HEADER_VALUE,
    }
    if bearer_token:
        hdrs["Authorization"] = f"Bearer {bearer_token}"
    if extra_headers:
        hdrs.update(extra_headers)
    body_bytes: bytes | None = raw_body
    if json_payload is not None:
        hdrs["Content-Type"] = "application/json"
        body_bytes = json.dumps(json_payload, separators=(",", ":")).encode("utf-8")
    req = urllib.request.Request(url, data=body_bytes, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            raw = resp.read().decode("utf-8")
            parsed = json.loads(raw) if raw.strip() else {}
            return parsed if isinstance(parsed, dict) else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP_{exc.code}:{detail[:400]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"NETWORK_ERROR:{exc.reason}") from exc
    except OSError as exc:
        # Read timeout or connection reset while reading the body (not wrapped by urllib).
        raise RuntimeError(f"NETWORK_ERROR:{type(exc).__name__}:{exc}") from exc
    except ValueError as exc:
        # A 2xx answer that is not JSON (proxy error page, truncated body, bad encoding).
        raise RuntimeError(f"INVALID_JSON_RESPONSE:{str(exc)[:200]}") from exc


def upload_azure_sas_block_blob(
    *,
    sas_url: str,
    payload_bytes: bytes,
    content_type: str,
    max_block_bytes: int = DEFAULT_SAS_BLOCK_BYTES,
    timeout_seconds: int = 180,
) -> int:
    """Uploads `payload_bytes` to an Azure Blob SAS URL via `comp=block` + XML `comp=blocklist`."""
    blk_size = max(64 * 1024, int(max_block_bytes or DEFAULT_SAS_BLOCK_BYTES))
    sep = "&" if "?" in sas_url else "?"
    block_ids: list[str] = []
    offset = 0
    idx = 0
    total_len = len(payload_bytes)
    while offset < total_len:
        chunk = payload_bytes[offset : offset + blk_size]
        offset += len(chunk)
        idx += 1
        bid = base64.b64encode(f"blk-{idx:06d}".encode("ascii")).decode("ascii")
        block_ids.append(bid)
        blk_url = f"{sas_url}{sep}{urllib.parse.urlencode({'comp': 'block', 'blockid': bid})}"
        put_req = urllib.request.Request(
            blk_url,
            data=chunk,
            headers={
                "Content-Length": str(len(chunk)),
                "x-ms-version": "2024-11-04",
            },
            method="PUT",
        )
        try:
            with urllib.request.urlopen(put_req, timeout=timeout_seconds) as resp:
                resp.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"SAS_BLOCK_PUT_HTTP_{exc.code}:{detail[:300]}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"SAS_BLOCK_PUT_NETWORK_ERROR:{exc.reason}") from exc

    root = ET.Element("BlockList")
    for bid in block_ids:
        elem = ET.SubElement(root, "Latest")
        elem.text = bid
    xml_bytes = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    commit_url = f"{sas_url}{sep}{urllib.parse.urlencode({'comp': 'blocklist'})}"
    commit_req = urllib.request.Request(
        commit_url,
        data=xml_bytes,
        headers={
            "Content-Type": "application/xml",
            "Content-Length": str(len(xml_bytes)),
            "x-ms-blob-content-type": content_type,
            "x-ms-version": "2024-11-04",
        },
        method="PUT",
    )
    try:
        with urllib.request.urlopen(commit_req, timeout=timeout_seconds) as resp:
            resp.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"SAS_BLOCKLIST_HTTP_{exc.code}:{detail[:300]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"SAS_BLOCKLIST_NETWORK_ERROR:{exc.reason}") from exc
    return len(block_ids)


def _demand_packet_idempotency_key(
    root_dir: Path,
    pkt_group: str,
    chunk: list[PinnedFileCandidate],
) -> str:
    """Idempotency key for one packet; the gateway maps each key to one quote case.

    A named packet folder keys on its identity (watch folder name + packet folder name), so a
    retry after a partial failure, a file added later, or a second 200-file chunk all land in
    the same case. Loose files in the watch root have no folder identity and keep a key derived
    from their content.
    """
    if pkt_group == "root-intake":
        sha_join = ",".join(sorted(c.sha256_hex for c in chunk))
        seed = f"{pkt_group}:{sha_join}"
    else:
        seed = f"folder:{root_dir.name}/{pkt_group}"
    return f"pkt-demand-{hashlib.sha256(seed.encode('utf-8')).hexdigest()[:40]}"


def _is_http_header_safe(value: str) -> bool:
    """True when `value` can be sent as an HTTP header as-is (printable ASCII only)."""
    return bool(value) and all(32 <= ord(ch) < 127 for ch in value)


def _sync_demand_plane(
    *,
    root_dir: Path,
    endpoints: dict[str, str],
    bearer_token: str,
    watermark_store: LocalWatermarkStore,
    pending_candidates: list[PinnedFileCandidate],
    prefer_sas: bool = False,
) -> tuple[int, int, int]:
    """Executes Demand intake preflight -> stream/SAS upload -> SAS commit per packet subfolder."""
    packets: dict[str, list[PinnedFileCandidate]] = {}
    for cand in pending_candidates:
        parts = cand.relative_path.split("/")
        pkt_group = parts[0] if len(parts) > 1 else "root-intake"
        packets.setdefault(pkt_group, []).append(cand)

    dedup_skipped = 0
    uploaded = 0
    dead_lettered = 0

    for pkt_group, pkt_files in sorted(packets.items()):
        for batch_start in range(0, len(pkt_files), MAX_PREFLIGHT_BATCH_SIZE):
            chunk = pkt_files[batch_start : batch_start + MAX_PREFLIGHT_BATCH_SIZE]
            pkt_idem = _demand_packet_idempotency_key(root_dir, pkt_group, chunk)
            pf_payload: dict[str, object] = {
                "packet_idempotency_key": pkt_idem,
                "enquiry_title": pkt_group[:120],
                "files": [
                    {
                        "original_filename": Path(c.relative_path).name,
                        "normalized_relative_path": c.relative_path,
                        "declared_mime_type": _infer_mime_type(c.relative_path),
                        "declared_byte_size": c.byte_size,
                        "client_sha256": c.sha256_hex,
                    }
                    for c in chunk
                ],
            }
            try:
                pf_resp = _http_json_request(
                    endpoints["preflight"],
                    method="POST",
                    bearer_token=bearer_token,
                    json_payload=pf_payload,
                )
            except RuntimeError as exc:
                for c in chunk:
                    watermark_store.record_dead_letter("demand", c, "PREFLIGHT_FAILED", str(exc))
                    dead_lettered += 1
                continue

            case_uuid = str(pf_resp.get("quote_case_uuid") or "")
            rev_label = str(pf_resp.get("revision_label") or "R0")
            skipped_shas = {
                str(s).strip().lower() for s in (pf_resp.get("skipped_sha256s") or [])  # type: ignore[union-attr]
            }
            for cand in chunk:
                if cand.sha256_hex in skipped_shas:
                    watermark_store.mark_synced(
                        "demand",
                        cand,
                        {"quote_case_uuid": case_uuid, "dedup_skipped": True},
                    )
                    dedup_skipped += 1
                    continue
                try:
                    file_bytes = read_file_bytes_verified(root_dir / cand.relative_path, cand)
                    mime_type = _infer_mime_type(cand.relative_path)
                    original_filename = Path(cand.relative_path).name
                    # The stream lane carries the name and path in headers; a name that is not
                    # header-safe goes through the SAS lane, which carries them in JSON.
                    stream_lane_ok = _is_http_header_safe(cand.relative_path)
                    if cand.byte_size <= DEMAND_STREAM_MAX_BYTES and not prefer_sas and stream_lane_ok:
                        stream_qs = urllib.parse.urlencode(
                            {"quote_case_uuid": case_uuid, "revision_label": rev_label}
                        )
                        stream_resp = _http_json_request(
                            f"{endpoints['stream']}?{stream_qs}",
                            method="POST",
                            bearer_token=bearer_token,
                            raw_body=file_bytes,
                            extra_headers={
                                "Content-Type": mime_type,
                                "X-Content-Sha256": cand.sha256_hex,
                                "X-Relative-Path": cand.relative_path,
                                "X-Original-Filename": original_filename,
                            },
                        )
                        upload_session_id = str(stream_resp["upload_session_id"])
                    else:
                        mint_resp = _http_json_request(
                            endpoints["sas_mint"],
                            method="POST",
                            bearer_token=bearer_token,
                            json_payload={
                                "quote_case_uuid": case_uuid,
                                "revision_label": rev_label,
                                "original_filename": Path(cand.relative_path).name,
                                "normalized_relative_path": cand.relative_path,
                                "declared_mime_type": mime_type,
                                "declared_byte_size": cand.byte_size,
                                "client_sha256": cand.sha256_hex,
                            },
                        )
                        upload_session_id = str(mint_resp["upload_session_id"])
                        sas_url = str(mint_resp["upload_sas_url"])
                        max_blk = int(mint_resp.get("max_block_bytes") or DEFAULT_SAS_BLOCK_BYTES)  # type: ignore[arg-type]
                        upload_azure_sas_block_blob(
                            sas_url=sas_url,
                            payload_bytes=file_bytes,
                            content_type=mime_type,
                            max_block_bytes=max_blk,
                        )

                    commit_resp = _http_json_request(
                        endpoints["sas_commit"],
                        method="POST",
                        bearer_token=bearer_token,
                        json_payload={
                            "quote_case_uuid": case_uuid,
                            "revision_label": rev_label,
                            "upload_session_id": upload_session_id,
                            "expected_sha256": cand.sha256_hex,
                            "packet_idempotency_key": pkt_idem,
                        },
                    )
                    watermark_store.mark_synced("demand", cand, commit_resp)
                    uploaded += 1
                except Exception as exc:
                    watermark_store.record_dead_letter(
                        "demand", cand, "DEMAND_UPLOAD_FAILED", str(exc)
                    )
                    dead_lettered += 1

    return dedup_skipped, uploaded, dead_lettered


# The only check-hashes answers that mean "the server already holds this content".
_SUPPLY_ALREADY_ON_SERVER_DISPOSITIONS: frozenset[str] = frozenset(
    {"SKIP_ALREADY_COMMITTED", "REPROCESS_SERVER_CACHED_NO_UPLOAD"}
)


def _sync_supply_plane(
    *,
    root_dir: Path,
    endpoints: dict[str, str],
    bearer_token: str,
    watermark_store: LocalWatermarkStore,
    pending_candidates: list[PinnedFileCandidate],
) -> tuple[int, int, int]:
    """Executes Supply daemon `check-hashes` -> `sas-init` -> Azure SAS block PUT -> `sas-commit`."""
    dedup_skipped = 0
    uploaded = 0
    dead_lettered = 0

    for batch_start in range(0, len(pending_candidates), MAX_PREFLIGHT_BATCH_SIZE):
        chunk = pending_candidates[batch_start : batch_start + MAX_PREFLIGHT_BATCH_SIZE]
        by_rel = {c.relative_path: c for c in chunk}
        pf_payload: dict[str, object] = {
            "door_kind": "D2_CLI_AUTHENTICATED_SEEDER",
            "batch_label": f"Daemon Sync ({root_dir.name})",
            "candidates": [
                {
                    "client_sha256": c.sha256_hex,
                    "byte_size": c.byte_size,
                    "relative_path": c.relative_path,
                    "declared_mime_type": _infer_mime_type(c.relative_path),
                }
                for c in chunk
            ],
        }
        try:
            pf_resp = _http_json_request(
                endpoints["preflight"],
                method="POST",
                bearer_token=bearer_token,
                json_payload=pf_payload,
            )
        except RuntimeError as exc:
            for c in chunk:
                watermark_store.record_dead_letter("supply", c, "CHECK_HASHES_FAILED", str(exc))
                dead_lettered += 1
            continue

        plan = pf_resp.get("plan") if isinstance(pf_resp.get("plan"), dict) else pf_resp
        assert isinstance(plan, dict)
        batch_id = str(plan.get("batch_id") or "")
        decisions = plan.get("decisions") or plan.get("items") or []
        if not isinstance(decisions, list):
            decisions = []

        handled_rels: set[str] = set()
        for item in decisions:
            if not isinstance(item, dict):
                continue
            rel = str(item.get("relative_path") or "")
            cand = by_rel.get(rel)
            if cand is None:
                continue
            handled_rels.add(rel)
            disp = str(item.get("disposition") or "")
            if disp in _SUPPLY_ALREADY_ON_SERVER_DISPOSITIONS:
                watermark_store.mark_synced(
                    "supply",
                    cand,
                    {"batch_id": batch_id, "disposition": disp},
                )
                dedup_skipped += 1
                continue
            if disp == "BLOCKED_PREVIOUSLY_SECURITY_REJECTED":
                watermark_store.record_dead_letter(
                    "supply", cand, "SUPPLY_BLOCKED_SECURITY_REJECTED", f"batch_id={batch_id}"
                )
                dead_lettered += 1
                continue
            if disp not in ("UPLOAD_REQUIRED", "PROCEED_UPLOAD_REQUIRED"):
                # In flight on the server, or a disposition this client does not know: the file
                # is not confirmed stored, so it stays pending and is checked again next run.
                continue

            try:
                file_bytes = read_file_bytes_verified(root_dir / cand.relative_path, cand)
                mime_type = _infer_mime_type(cand.relative_path)
                init_resp = _http_json_request(
                    endpoints["sas_init"],
                    method="POST",
                    bearer_token=bearer_token,
                    json_payload={
                        "batch_id": batch_id,
                        "job_id": item.get("job_id"),
                        "door_kind": "D2_CLI_AUTHENTICATED_SEEDER",
                        "relative_path": cand.relative_path,
                        "declared_mime_type": mime_type,
                        "declared_byte_size": cand.byte_size,
                        "client_sha256": cand.sha256_hex,
                    },
                )
                sas_sess = (
                    init_resp.get("sas_session")
                    if isinstance(init_resp.get("sas_session"), dict)
                    else init_resp
                )
                assert isinstance(sas_sess, dict)
                sas_url = str(
                    sas_sess.get("sas_upload_url") or sas_sess.get("upload_sas_url") or ""
                )
                upload_id = str(
                    sas_sess.get("upload_id") or sas_sess.get("upload_session_id") or ""
                )
                if not sas_url or not upload_id:
                    raise RuntimeError("EMPTY_SUPPLY_SAS_SESSION")
                upload_azure_sas_block_blob(
                    sas_url=sas_url,
                    payload_bytes=file_bytes,
                    content_type=mime_type,
                )
                commit_resp = _http_json_request(
                    endpoints["sas_commit"],
                    method="POST",
                    bearer_token=bearer_token,
                    json_payload={
                        "upload_id": upload_id,
                        "wait_for_quarantine_scan": False,
                        "defer_quarantine_scan_worker": True,
                    },
                )
                watermark_store.mark_synced("supply", cand, commit_resp)
                uploaded += 1
            except Exception as exc:
                watermark_store.record_dead_letter(
                    "supply", cand, "SUPPLY_UPLOAD_FAILED", str(exc)
                )
                dead_lettered += 1

        # Candidates the server did not mention are not marked synced: nothing says they were
        # stored. They stay pending and are offered again on the next run.

    return dedup_skipped, uploaded, dead_lettered


def _resolve_daemon_bearer_token(args: argparse.Namespace) -> str | None:
    direct_tok = (args.bearer_token or os.environ.get("SYNC_BEARER_TOKEN") or "").strip()
    if direct_tok:
        return direct_tok
    tid = (args.tenant_id or os.environ.get("SYNC_ENTRA_TENANT_ID") or "").strip()
    cid = (args.client_id or os.environ.get("SYNC_ENTRA_CLIENT_ID") or "").strip()
    x5t = (args.cert_x5t_s256 or os.environ.get("SYNC_CERT_X5T_S256") or "").strip()
    key_name = (args.cng_key_name or os.environ.get("SYNC_CNG_KEY_NAME") or "").strip()
    if not (tid and cid and x5t and key_name):
        return None
    scope = (args.scope or os.environ.get("SYNC_SCOPE") or "").strip() or None
    tok_url = (args.token_url or os.environ.get("SYNC_TOKEN_URL") or "").strip() or None
    return acquire_entra_client_credentials_token(
        entra_tenant_id=tid,
        client_id=cid,
        cert_x5t_s256_b64url=x5t,
        cng_key_name=key_name,
        scope=scope,
        token_endpoint_override=tok_url,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Standalone Zero-Dependency Quotation Platform Sync Daemon CLI."
    )
    parser.add_argument(
        "--mode", required=True, choices=["demand", "supply"], help="Target sync plane."
    )
    parser.add_argument(
        "--watch-dir", required=True, type=Path, help="Local folder to watch and sync."
    )
    parser.add_argument(
        "--base-url", default="https://localhost:8000", help="Gateway HTTPS base URL."
    )
    parser.add_argument(
        "--init-plane-lock", action="store_true", help="Initialize .platform-sync-plane.json."
    )
    parser.add_argument(
        "--test-connection", action="store_true", help="Validate plane lock & gateway reachability."
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Scan & verify locally without network uploads."
    )
    parser.add_argument(
        "--quiet-seconds",
        type=int,
        default=DEBOUNCE_QUIET_SECONDS,
        help="File settle debounce window in seconds.",
    )
    parser.add_argument("--state-db", type=Path, default=None, help="Optional SQLite watermark DB path.")
    parser.add_argument("--bearer-token", default=None, help="Pre-acquired OAuth2 Bearer token.")
    parser.add_argument("--tenant-id", default=None, help="Entra directory tenant UUID.")
    parser.add_argument("--client-id", default=None, help="Entra daemon client application UUID.")
    parser.add_argument("--cert-x5t-s256", default=None, help="Base64url SHA-256 thumbprint (`x5t#S256`).")
    parser.add_argument("--cng-key-name", default=None, help="Windows CNG non-exportable RSA-3072 key name.")
    parser.add_argument("--scope", default=None, help="OAuth2 scope (defaults to api://<client-id>/.default).")
    parser.add_argument("--token-url", default=None, help="Optional OAuth2 token endpoint override.")
    parser.add_argument(
        "--prefer-sas",
        action="store_true",
        help="Force Azure Blob SAS block upload even for Demand files <= 25 MiB.",
    )
    args = parser.parse_args(argv)

    root_dir = args.watch_dir.resolve()
    if not root_dir.is_dir():
        print(f"ERROR: Watch directory does not exist: {root_dir}", file=sys.stderr)
        return 2

    lock_doc = enforce_or_initialize_plane_lock(
        root_dir, args.mode, allow_init=bool(args.init_plane_lock)
    )
    candidates = scan_watched_directory(root_dir, quiet_seconds=max(0, int(args.quiet_seconds)))
    endpoints = resolve_mode_endpoints(args.base_url, args.mode)

    # The connection test runs first so that `--test-connection --dry-run` (the installers'
    # preflight) really tests the connection; neither flag uploads anything.
    if args.test_connection:
        try:
            tok = _resolve_daemon_bearer_token(args)
            health_url = f"{args.base_url.rstrip('/')}/api/v1/healthz"
            _http_json_request(health_url, method="GET", bearer_token=tok, timeout_seconds=15)
        except Exception as exc:
            print(f"CONNECTION_TEST_FAILED: {exc}", file=sys.stderr)
            return 3
        print(
            json.dumps(
                {
                    "status": "CONNECTION_OK",
                    "dry_run": bool(args.dry_run),
                    "plane_lock": lock_doc,
                    "mode": args.mode,
                    "watch_dir": str(root_dir),
                    "candidate_count": len(candidates),
                    "endpoints": endpoints,
                },
                indent=2,
                sort_keys=True,
            )
        )
        return 0

    if args.dry_run:
        summary: dict[str, object] = {
            "status": "DRY_RUN_OK",
            "mode": args.mode,
            "watch_dir": str(root_dir),
            "plane_lock": lock_doc,
            "candidate_count": len(candidates),
            "endpoints": endpoints,
        }
        print(json.dumps(summary, indent=2, sort_keys=True))
        return 0

    try:
        bearer_token = _resolve_daemon_bearer_token(args)
    except Exception as exc:
        print(f"AUTH_TOKEN_ACQUISITION_FAILED: {exc}", file=sys.stderr)
        return 3
    if not bearer_token:
        print(
            "ERROR: Missing daemon OAuth2 credentials (--tenant-id, --client-id, --cert-x5t-s256, "
            "--cng-key-name or --bearer-token / SYNC_BEARER_TOKEN).",
            file=sys.stderr,
        )
        return 3

    db_path = (args.state_db or (root_dir / WATERMARK_DB_FILENAME)).resolve()
    store = LocalWatermarkStore(db_path)
    try:
        pending: list[PinnedFileCandidate] = []
        watermark_skipped = 0
        for cand in candidates:
            if store.is_synced(args.mode, cand):
                watermark_skipped += 1
            else:
                pending.append(cand)

        if not pending:
            run_status = "COMPLETED"
            dedup_skipped = 0
            uploaded = 0
            dead_lettered = 0
        elif args.mode == "demand":
            dedup_skipped, uploaded, dead_lettered = _sync_demand_plane(
                root_dir=root_dir,
                endpoints=endpoints,
                bearer_token=bearer_token,
                watermark_store=store,
                pending_candidates=pending,
                prefer_sas=bool(args.prefer_sas),
            )
            run_status = (
                "COMPLETED"
                if dead_lettered == 0
                else ("PARTIAL_DLQ" if uploaded > 0 or dedup_skipped > 0 else "FAILED")
            )
        else:
            dedup_skipped, uploaded, dead_lettered = _sync_supply_plane(
                root_dir=root_dir,
                endpoints=endpoints,
                bearer_token=bearer_token,
                watermark_store=store,
                pending_candidates=pending,
            )
            run_status = (
                "COMPLETED"
                if dead_lettered == 0
                else ("PARTIAL_DLQ" if uploaded > 0 or dedup_skipped > 0 else "FAILED")
            )
    finally:
        store.close()

    live_summary: dict[str, object] = {
        "status": run_status,
        "mode": args.mode,
        "watch_dir": str(root_dir),
        "state_db": str(db_path),
        "candidate_count": len(candidates),
        "watermark_skipped_count": watermark_skipped,
        "dedup_skipped_count": dedup_skipped,
        "uploaded_count": uploaded,
        "dead_letter_count": dead_lettered,
        "endpoints": endpoints,
    }
    print(json.dumps(live_summary, indent=2, sort_keys=True))
    return 4 if run_status == "FAILED" else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
