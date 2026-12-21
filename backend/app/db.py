"""Tables, and a transaction helper that behaves the same on SQLite (your computer) and PostgreSQL (online)."""
from contextlib import contextmanager

from sqlalchemy import JSON, Boolean, Column, Float, ForeignKey, Index, Integer, MetaData, String, Table, Text, UniqueConstraint, create_engine, event, text

from .settings import DATABASE_URL

LITE = DATABASE_URL.startswith("sqlite")
engine = create_engine(DATABASE_URL, pool_pre_ping=True, **({"connect_args": {"timeout": 15}} if LITE else {"pool_size": 5, "max_overflow": 5}))
meta = MetaData()

users = Table(
    "users", meta,
    Column("id", Integer, primary_key=True),
    Column("name", String(40), unique=True, nullable=False),
    Column("password", String(200), nullable=False),
)
sessions = Table(
    "sessions", meta,
    Column("token", String(64), primary_key=True),  # a hash, so a stolen database can't be used to sign in
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    Column("expires", Float, nullable=False),
)
# The message itself is never saved, only what's needed to recognise the same scammer again
reports = Table(
    "reports", meta,
    Column("id", String(32), primary_key=True),
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), index=True),  # empty for the examples
    Column("example", Boolean, nullable=False),
    Column("kind", String(30), nullable=False),
    Column("copy_of", String(64), nullable=False),  # fingerprint of the whole message
    Column("wording", JSON, nullable=False),
    Column("campaign", String(32), index=True),  # empty until the worker has linked it
    Column("created", Float, nullable=False),
    UniqueConstraint("user_id", "copy_of"),
)
clues = Table(
    "clues", meta,
    Column("report_id", ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
    Column("key", String(64), primary_key=True),  # a keyed hash of the phone number, address or website
    Column("kind", String(12), nullable=False),
    Column("shown", String(80), nullable=False),  # for example "•••• 0142"
    Index("clues_by_key", "key"),
)
outbox = Table(
    "outbox", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("report_id", String(32), nullable=False),
    Column("sent", Boolean, nullable=False, default=False, index=True),
)
buckets = Table("buckets", meta, Column("key", String(80), primary_key=True), Column("tokens", Float, nullable=False), Column("at", Float, nullable=False))
lookups = Table("lookups", meta, Column("key", String(300), primary_key=True), Column("value", Text), Column("at", Float, nullable=False))

if LITE:
    @event.listens_for(engine, "connect")
    def _setup(connection, _):
        connection.isolation_level = None  # we say BEGIN ourselves, below
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA journal_mode=WAL")

    @event.listens_for(engine, "begin")
    def _begin(connection):
        connection.exec_driver_sql("BEGIN IMMEDIATE")


@contextmanager
def transaction(lock: str = ""):
    """Everything inside happens completely or not at all. Transactions with the same lock take turns."""
    with engine.begin() as c:
        if lock and not LITE:
            c.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": lock})
        yield c


def create():
    with transaction("create") as c:
        meta.create_all(c)
