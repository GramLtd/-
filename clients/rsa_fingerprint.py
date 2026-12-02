#!/usr/bin/env python3
"""MTProto fingerprint of an RSA public key (PKCS#1 PEM): lower 64 bits of SHA1(n, e as TL bytes)."""
import base64
import hashlib
import sys


def _der_ints(der: bytes) -> list[int]:
    def length(i):
        n = der[i]; i += 1
        if n < 0x80:
            return n, i
        k = n & 0x7F
        return int.from_bytes(der[i:i + k], "big"), i + k
    assert der[0] == 0x30
    _, i = length(1)
    out = []
    while i < len(der):
        assert der[i] == 0x02
        n, i = length(i + 1)
        out.append(int.from_bytes(der[i:i + n], "big")); i += n
    return out


def _tl_bytes(b: bytes) -> bytes:
    head = bytes([len(b)]) if len(b) < 254 else b"\xfe" + len(b).to_bytes(3, "little")
    data = head + b
    return data + b"\x00" * (-len(data) % 4)


def fingerprint(pem: str) -> int:
    body = "".join(l for l in pem.strip().splitlines() if "-----" not in l)
    n, e = _der_ints(base64.b64decode(body))
    raw = lambda x: x.to_bytes((x.bit_length() + 7) // 8, "big")
    h = hashlib.sha1(_tl_bytes(raw(n)) + _tl_bytes(raw(e))).digest()
    return int.from_bytes(h[-8:], "little")


if __name__ == "__main__":
    print(hex(fingerprint(open(sys.argv[1]).read())))
