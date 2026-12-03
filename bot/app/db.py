from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.ext.asyncio import AsyncAttrs, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .config import settings

engine = create_async_engine(settings.database_url, pool_pre_ping=True)
Session = async_sessionmaker(engine, expire_on_commit=False)


class Base(AsyncAttrs, DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # telegram user id
    username: Mapped[str | None] = mapped_column(String(64))
    first_name: Mapped[str | None] = mapped_column(String(128))
    lang: Mapped[str] = mapped_column(String(2), default="ru")
    notify: Mapped[bool] = mapped_column(Boolean, default=True)
    stars: Mapped[int] = mapped_column(Integer, default=0)       # internal LarpGram stars
    ton_nano: Mapped[int] = mapped_column(BigInteger, default=0)  # internal TON balance
    referrer_id: Mapped[int | None] = mapped_column(BigInteger)
    referrals: Mapped[int] = mapped_column(Integer, default=0)
    last_daily: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    banned: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Number(Base):
    __tablename__ = "numbers"
    phone: Mapped[str] = mapped_column(String(20), primary_key=True)  # digits only, e.g. 79291234567
    owner_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(8))  # free | paid
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    method: Mapped[str] = mapped_column(String(8))   # xtr | ton | balance
    purpose: Mapped[str] = mapped_column(String(64))  # "number:888..." | "topup:500"
    amount: Mapped[int] = mapped_column(BigInteger)   # stars or nanoton
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending|paid|expired
    comment: Mapped[str | None] = mapped_column(String(32), unique=True)
    external_id: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(32), primary_key=True)
    value: Mapped[str] = mapped_column(String(256))


# columns added after the first release (create_all does not add columns to existing tables)
MIGRATIONS = [
    "ALTER TABLE user_gifts ADD COLUMN IF NOT EXISTS resell_stars INTEGER",
    "ALTER TABLE user_gifts ADD COLUMN IF NOT EXISTS resell_ton BIGINT",
    "ALTER TABLE user_gifts ADD COLUMN IF NOT EXISTS resell_since INTEGER",
    "ALTER TABLE user_gifts ADD COLUMN IF NOT EXISTS pinned INTEGER",
]


async def init_db() -> None:
    from sqlalchemy import text
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        if conn.dialect.name == "postgresql":
            for sql in MIGRATIONS:
                await conn.execute(text(sql))


async def get_setting(session, key: str, default: int) -> int:
    row = await session.get(Setting, key)
    return int(row.value) if row else default


async def set_setting(session, key: str, value: int) -> None:
    row = await session.get(Setting, key)
    if row:
        row.value = str(value)
    else:
        session.add(Setting(key=key, value=str(value)))


# ---------------------------------------------------------------------------
# LarpGram gifts. Exist only inside LarpGram; no real-world value.
# User ids here are LarpGram (messenger) user ids, not Telegram ids.
# ---------------------------------------------------------------------------
class GiftType(Base):
    __tablename__ = "gift_types"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(64))
    stars: Mapped[int] = mapped_column(Integer)            # price
    convert_stars: Mapped[int] = mapped_column(Integer)    # refund when converted
    upgrade_stars: Mapped[int] = mapped_column(Integer)    # price of NFT upgrade
    doc_id: Mapped[int] = mapped_column(BigInteger)        # sticker document id on the server
    limited_total: Mapped[int | None] = mapped_column(Integer)
    sold: Mapped[int] = mapped_column(Integer, default=0)
    upgraded: Mapped[int] = mapped_column(Integer, default=0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    sort: Mapped[int] = mapped_column(Integer, default=0)


class GiftAttr(Base):
    """NFT attributes: model (per gift type), pattern and backdrop (shared)."""
    __tablename__ = "gift_attrs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(10))           # model | pattern | backdrop
    gift_type_id: Mapped[int | None] = mapped_column(Integer, index=True)
    name: Mapped[str] = mapped_column(String(64))
    rarity_permille: Mapped[int] = mapped_column(Integer)
    doc_id: Mapped[int | None] = mapped_column(BigInteger)  # model / pattern sticker
    # backdrop colors (0xRRGGBB)
    center_color: Mapped[int | None] = mapped_column(Integer)
    edge_color: Mapped[int | None] = mapped_column(Integer)
    pattern_color: Mapped[int | None] = mapped_column(Integer)
    text_color: Mapped[int | None] = mapped_column(Integer)


class UserGift(Base):
    __tablename__ = "user_gifts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    gift_type_id: Mapped[int] = mapped_column(Integer, index=True)
    owner_id: Mapped[int] = mapped_column(BigInteger, index=True)
    from_id: Mapped[int | None] = mapped_column(BigInteger)
    message: Mapped[str | None] = mapped_column(String(255))
    name_hidden: Mapped[bool] = mapped_column(Boolean, default=False)
    unsaved: Mapped[bool] = mapped_column(Boolean, default=False)   # hidden from profile
    converted: Mapped[bool] = mapped_column(Boolean, default=False)
    prepaid_upgrade: Mapped[bool] = mapped_column(Boolean, default=False)
    date: Mapped[int] = mapped_column(Integer)
    # NFT fields (set after upgrade)
    unique_num: Mapped[int | None] = mapped_column(Integer)
    slug: Mapped[str | None] = mapped_column(String(80), unique=True)
    model_id: Mapped[int | None] = mapped_column(Integer)
    pattern_id: Mapped[int | None] = mapped_column(Integer)
    backdrop_id: Mapped[int | None] = mapped_column(Integer)
    upgraded_at: Mapped[int | None] = mapped_column(Integer)
    # internal NFT market: asking price in stars and/or TON (nanoton); None = not for sale
    resell_stars: Mapped[int | None] = mapped_column(Integer)
    resell_ton: Mapped[int | None] = mapped_column(BigInteger)
    resell_since: Mapped[int | None] = mapped_column(Integer)
    pinned: Mapped[int | None] = mapped_column(Integer)            # order on the profile top, 1 = first


class EmojiStatus(Base):
    """Emoji status shown next to a LarpGram user's name: a custom emoji or a worn NFT."""
    __tablename__ = "emoji_statuses"
    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)   # LarpGram user id
    document_id: Mapped[int | None] = mapped_column(BigInteger)
    gift_id: Mapped[int | None] = mapped_column(Integer)                 # worn NFT (user_gifts.id)
    until: Mapped[int | None] = mapped_column(Integer)


class MarketLot(Base):
    """Internal market for LarpGram numbers and @usernames (paid in internal stars).
    status: checking (server verifies a username) | active | transferring (server moves a username)
            | sold | cancelled | rejected"""
    __tablename__ = "market_lots"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(10))                  # number | username
    item: Mapped[str] = mapped_column(String(40), index=True)      # phone digits / username (as typed)
    seller_id: Mapped[int] = mapped_column(BigInteger, index=True)  # Telegram id
    seller_phone: Mapped[str | None] = mapped_column(String(20))   # account holding the username
    stars: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12), index=True)
    buyer_id: Mapped[int | None] = mapped_column(BigInteger)
    buyer_phone: Mapped[str | None] = mapped_column(String(20))
    error: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[int | None] = mapped_column(Integer)


class GiftCollection(Base):
    """A named group of gifts on a user's profile (the Gifts tab)."""
    __tablename__ = "gift_collections"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(BigInteger, index=True)       # LarpGram user id
    title: Mapped[str] = mapped_column(String(64))
    sort: Mapped[int] = mapped_column(Integer, default=0)


class GiftCollectionItem(Base):
    __tablename__ = "gift_collection_items"
    collection_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gift_id: Mapped[int] = mapped_column(Integer, primary_key=True)     # user_gifts.id
    pos: Mapped[int] = mapped_column(Integer, default=0)


class StarsTx(Base):
    """Every change of a wallet (stars or TON), shown as the Stars / TON history in the app."""
    __tablename__ = "stars_tx"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)        # users.id (wallet owner)
    stars: Mapped[int] = mapped_column(Integer, default=0)              # signed change
    ton_nano: Mapped[int] = mapped_column(BigInteger, default=0)        # signed change
    kind: Mapped[str] = mapped_column(String(24))
    title: Mapped[str | None] = mapped_column(String(128))
    peer_id: Mapped[int | None] = mapped_column(BigInteger)             # LarpGram user on the other side
    gift_id: Mapped[int | None] = mapped_column(Integer)                # user_gifts.id
    date: Mapped[int] = mapped_column(Integer)


def add_tx(s, user, kind: str, stars: int = 0, ton_nano: int = 0, title: str | None = None,
           peer_id: int | None = None, gift_id: int | None = None) -> None:
    """Record a wallet change. Call it next to the balance change, in the same session."""
    import time
    if stars or ton_nano:
        s.add(StarsTx(user_id=user.id if hasattr(user, "id") else int(user), stars=stars, ton_nano=ton_nano,
                      kind=kind, title=title and title[:128], peer_id=peer_id, gift_id=gift_id, date=int(time.time())))


class ServerJob(Base):
    """Work for the LarpGram server that the bot cannot do itself (e.g. sign a sold number's
    old owner out of the account)."""
    __tablename__ = "server_jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(16))                  # logout
    phone: Mapped[str] = mapped_column(String(20))
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[int] = mapped_column(Integer)
