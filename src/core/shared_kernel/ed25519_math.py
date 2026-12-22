"""Pure-Stdlib Deterministic RFC-8032 Ed25519 Signatures (`src/core/shared_kernel/ed25519_math.py`).

Implements exact RFC-8032 Ed25519 key derivation and signing using Python arbitrary-precision
integers, `hashlib.sha512`, and `secrets` (`0` external C-extension SDKs, `0` floats, bit-for-bit
compatible with standard RFC-8032 / OpenSSL / `cryptography` Ed25519 verifiers).
"""

from __future__ import annotations

import hashlib
import secrets

_P: int = (1 << 255) - 19
_L: int = (1 << 252) + 27742317777372353535851937790883648493
_D: int = (-121665 * pow(121666, _P - 2, _P)) % _P
_I: int = pow(2, (_P - 1) // 4, _P)

_BY: int = (4 * pow(5, _P - 2, _P)) % _P
_BX2: int = ((_BY * _BY - 1) * pow(_D * _BY * _BY + 1, _P - 2, _P)) % _P
_BX_RAW: int = pow(_BX2, (_P + 3) // 8, _P)
if (_BX_RAW * _BX_RAW - _BX2) % _P != 0:
    _BX_RAW = (_BX_RAW * _I) % _P
_BX: int = (_P - _BX_RAW) if (_BX_RAW & 1) else _BX_RAW

# Extended Twisted Edwards point `(X, Y, Z, T)` with `x = X/Z, y = Y/Z, x*y = T/Z`
type _ExtPoint = tuple[int, int, int, int]
_BASE_POINT: _ExtPoint = (_BX % _P, _BY % _P, 1, (_BX * _BY) % _P)
_IDENTITY_POINT: _ExtPoint = (0, 1, 1, 0)


def _point_add(p: _ExtPoint, q: _ExtPoint) -> _ExtPoint:
    x1, y1, z1, t1 = p
    x2, y2, z2, t2 = q
    a = ((y1 - x1) * (y2 - x2)) % _P
    b = ((y1 + x1) * (y2 + x2)) % _P
    c = (t1 * 2 * _D * t2) % _P
    d = (z1 * 2 * z2) % _P
    e = (b - a) % _P
    f = (d - c) % _P
    g = (d + c) % _P
    h = (b + a) % _P
    return ((e * f) % _P, (g * h) % _P, (f * g) % _P, (e * h) % _P)


def _scalar_mult(scalar: int, pt: _ExtPoint) -> _ExtPoint:
    acc = _IDENTITY_POINT
    addend = pt
    k = scalar
    while k > 0:
        if k & 1:
            acc = _point_add(acc, addend)
        addend = _point_add(addend, addend)
        k >>= 1
    return acc


def _encode_point(pt: _ExtPoint) -> bytes:
    x, y, z, _ = pt
    zi = pow(z, _P - 2, _P)
    xn = (x * zi) % _P
    yn = (y * zi) % _P
    raw = bytearray(yn.to_bytes(32, "little"))
    raw[31] |= (xn & 1) << 7
    return bytes(raw)


def _clamp_scalar_and_prefix(seed_32: bytes) -> tuple[int, bytes]:
    if len(seed_32) != 32:
        raise ValueError("Ed25519 seed must be 32 bytes.")
    digest = hashlib.sha512(seed_32).digest()
    clamped = bytearray(digest[:32])
    clamped[0] &= 248
    clamped[31] &= 127
    clamped[31] |= 64
    return int.from_bytes(clamped, "little"), digest[32:]


def ed25519_generate_seed() -> bytes:
    """Generates 32 cryptographically random seed bytes."""
    return secrets.token_bytes(32)


def ed25519_public_from_seed(seed_32: bytes) -> bytes:
    """Derives the 32-byte RFC-8032 compressed public key from `seed_32`."""
    scalar, _ = _clamp_scalar_and_prefix(seed_32)
    return _encode_point(_scalar_mult(scalar, _BASE_POINT))


def ed25519_sign(seed_32: bytes, message: bytes) -> bytes:
    """Computes the 64-byte deterministic RFC-8032 Ed25519 signature over `message`."""
    scalar, prefix = _clamp_scalar_and_prefix(seed_32)
    pub_bytes = _encode_point(_scalar_mult(scalar, _BASE_POINT))
    r = int.from_bytes(hashlib.sha512(prefix + message).digest(), "little") % _L
    r_bytes = _encode_point(_scalar_mult(r, _BASE_POINT))
    k = int.from_bytes(hashlib.sha512(r_bytes + pub_bytes + message).digest(), "little") % _L
    s = (r + k * scalar) % _L
    return r_bytes + s.to_bytes(32, "little")


__all__ = [
    "ed25519_generate_seed",
    "ed25519_public_from_seed",
    "ed25519_sign",
]
