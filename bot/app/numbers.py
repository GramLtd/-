"""Private LarpGram login numbers. They exist only on the private server."""
import random
import re

from sqlalchemy import select

from .db import Number

PREFIXES = {
    "7": {"len": 11, "paid": False},    # +7 9XX XXX-XX-XX, free
    "888": {"len": 11, "paid": True},   # +888 0XXX XXXX
    "999": {"len": 10, "paid": True},   # +999 XXX XXXX
}


def digits(phone: str) -> str:
    return re.sub(r"\D", "", phone or "")


def prefix_of(phone: str) -> str | None:
    d = digits(phone)
    for p in ("888", "999", "7"):
        if d.startswith(p) and len(d) == PREFIXES[p]["len"]:
            return p
    return None


def is_valid(phone: str) -> bool:
    d = digits(phone)
    p = prefix_of(d)
    if not p:
        return False
    if p == "7":
        return d[1] == "9"
    if p == "888":
        return d[3] == "0"
    return True


def random_number(prefix: str) -> str:
    if prefix == "7":
        return "79" + "".join(random.choices("0123456789", k=9))
    if prefix == "888":
        return "8880" + "".join(random.choices("0123456789", k=7))
    return "999" + "".join(random.choices("0123456789", k=7))


def fmt(phone: str) -> str:
    d = digits(phone)
    p = prefix_of(d)
    if p == "7":
        return f"+7 {d[1:4]} {d[4:7]}-{d[7:9]}-{d[9:11]}"
    if p == "888":
        return f"+888 {d[3:7]} {d[7:11]}"
    if p == "999":
        return f"+999 {d[3:6]} {d[6:10]}"
    return "+" + d


def is_pretty(phone: str) -> bool:
    """Pretty = memorable tail: long runs, few distinct digits, sequences, mirrors."""
    d = digits(phone)
    p = prefix_of(d)
    tail = d[len(p):] if p else d
    if p == "888":
        tail = tail[1:]  # skip fixed 0
    if len(set(tail)) <= 3:
        return True
    if re.search(r"(\d)\1{3,}", tail):
        return True
    if tail == tail[::-1]:
        return True
    for i in range(len(tail) - 4):
        s = tail[i:i + 5]
        if s in "0123456789" or s in "9876543210":
            return True
    half = len(tail) // 2
    if tail[:half] == tail[half:2 * half]:
        return True
    return False


async def is_free(session, phone: str) -> bool:
    return (await session.get(Number, digits(phone))) is None


async def generate_free(session, prefix: str, pretty: bool | None = None, tries: int = 200) -> str:
    for _ in range(tries):
        n = random_number(prefix)
        if pretty is not None and is_pretty(n) != pretty:
            continue
        if await is_free(session, n):
            return n
    raise RuntimeError("no free number")


def random_pretty(prefix: str) -> str:
    """Build a memorable candidate directly (random search finds them rarely)."""
    d = random.choice("0123456789")
    e = random.choice("0123456789")
    n = PREFIXES[prefix]["len"] - len(prefix) - (1 if prefix == "888" else 0)
    patterns = [
        d * n,
        (d + e) * (n // 2) + d * (n % 2),
        "".join(random.choices("0123456789", k=n - 4)) + d * 4,
        d * 3 + "".join(random.choices("0123456789", k=n - 6)) + d * 3,
    ]
    tail = random.choice(patterns)[:n]
    head = prefix + ("0" if prefix == "888" else "")
    if prefix == "7":
        head, tail = "79", tail[1:]
    return head + tail


async def suggestions(session, prefix: str, pretty: bool, count: int = 6) -> list[str]:
    out: list[str] = []
    for _ in range(400):
        if len(out) >= count:
            break
        n = random_pretty(prefix) if pretty else random_number(prefix)
        if is_pretty(n) != pretty or n in out:
            continue
        if await is_free(session, n):
            out.append(n)
    return out


async def user_numbers(session, user_id: int) -> list[Number]:
    res = await session.execute(
        select(Number).where(Number.owner_id == user_id, Number.active.is_(True)).order_by(Number.created_at)
    )
    return list(res.scalars())
