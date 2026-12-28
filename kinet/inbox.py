"""Optional, bounded local delivery inbox for one predictor sequence.

Only open trusted Kinet inbox directories. A receipt covers the local SQLite
transaction. A separate application must handle its own external effects.
"""
from contextlib import contextmanager
import sqlite3

from . import archive, archive_store as store, core
from .archive_store import require
from .workspace import decode

SCHEMA = "kinet.inbox/1"
RECEIPT = "kinet.inbox-receipt/1"
START = store.START
MAX_BATCHES = 512
MAX_BYTES = 64 * 1024 * 1024
FILE = "delivery.sqlite"
_CREATE = """CREATE TABLE batches (
    pos INTEGER PRIMARY KEY,
    digest TEXT UNIQUE NOT NULL,
    request BLOB NOT NULL
)"""


@contextmanager
def _transaction(path, *, create=False, writing=False):
    root = store.directory(path, create=create)
    db = root / FILE
    if create:
        db.touch(exist_ok=False)
    store.regular(db)
    for name in ("-journal", "-shm", "-wal"):
        try:
            store.regular(root / (FILE + name))
        except FileNotFoundError:
            pass
    try:
        conn = sqlite3.connect(db.as_uri() + "?mode=rw", uri=True, isolation_level=None, timeout=3)
        try:
            conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, core.MAX_TEXT_BYTES + 4096)
            conn.execute("PRAGMA trusted_schema=OFF")
            conn.execute("PRAGMA synchronous=FULL")
            if not writing:
                conn.execute("PRAGMA query_only=ON")
            conn.execute("BEGIN IMMEDIATE" if writing else "BEGIN")
            if create:
                conn.execute(_CREATE)
            require(conn.execute("SELECT type,sql FROM sqlite_master WHERE sql IS NOT NULL").fetchall()
                    == [("table", _CREATE)], "Unexpected inbox layout")
            yield conn
            conn.commit()
        finally:
            conn.close()  # rolls back any unfinished transaction
    except sqlite3.Error as exc:
        raise ValueError("Inbox unavailable or damaged. Recheck the last receipt before retrying") from exc


def create(path):
    """Create a fresh directory. Existing directories are never adopted."""
    with _transaction(path, create=True, writing=True):
        pass
    return {"schema": SCHEMA, "head": START}


def _check(batch):
    core._fields(batch, {"schema", "previous", "run_id", "seq", "predictor", "streams",
                         "as_of_ns", "deliveries"}, "inbox batch")
    require(batch["schema"] == SCHEMA and store._digest(batch["previous"]), "Invalid inbox header")
    cut = core._integer(batch["as_of_ns"], "as_of_ns", 0, core._SAFE_INT)
    rows = batch["deliveries"]
    require(type(rows) is list and len(rows) <= core.MAX_EVENTS, "Invalid batch size")
    for pair in rows:
        require(type(pair) is list and len(pair) == 2, "Expected [visibility_ns, packet]")
        if pair[0] is None:
            require(pair[1] is None, "Omit unknown payloads. Use [null, null]")
        else:
            core._integer(pair[0], "predictor_visible_ns", 0, cut)
    return store.encode({key: batch[key] for key in ("run_id", "seq", "predictor", "streams")})


class _Prefix:
    def __init__(self):
        self.head = START
        self.identity = self.gate = self.receipt = None
        self.count = self.size = self.total = 0

    def apply(self, batch, raw):
        identity = _check(batch)
        require(batch["previous"] == self.head, "Stale or conflicting inbox predecessor")
        require(len(raw) <= core.MAX_TEXT_BYTES and self.size + len(raw) <= MAX_BYTES
                and self.count < MAX_BATCHES, "Inbox limit reached")
        if self.gate is None:
            self.gate = archive.DeliveryGate(batch["run_id"], batch["seq"], batch["predictor"],
                                             batch["streams"])
            self.identity = identity
        else:
            require(identity == self.identity, "Inbox source or calibration changed")
            require(batch["as_of_ns"] > self.gate.watermark, "Expected a strictly newer cutoff")
        rows = self.gate.advance(batch["as_of_ns"], batch["deliveries"])
        self.count += 1
        self.size += len(raw)
        self.total += len(rows)
        # Commit to both the original request and the derived output.
        payload = store.checksum(store.encode(rows))
        self.head = store.checksum(raw + b"\n" + payload.encode("ascii"))
        self.receipt = dict(schema=RECEIPT, receipt=self.head, previous=batch["previous"],
                            index=self.count, as_of_ns=self.gate.watermark,
                            events=len(rows), cumulative=self.total, output_sha256=payload)
        return rows


def _scan(conn, *, target=None, request=None):
    state = _Prefix()
    retry = None
    for pos, digest, raw in conn.execute("SELECT pos,digest,request FROM batches ORDER BY pos"):
        require(pos == state.count + 1 and type(raw) is bytes, "Missing inbox batch")
        batch = decode(raw.decode("ascii"))
        require(store.encode(batch) == raw, "Noncanonical inbox entry")
        rows = state.apply(batch, raw)
        require(state.head == digest, "Inbox receipt mismatch")
        if raw == request:
            retry = state.receipt
        if target == digest:
            return state, rows
    require(target is None, "Receipt absent from this inbox")
    return state, retry


def commit(path, batch):
    """Return a receipt after commit. An exact retry returns the original receipt."""
    _check(batch)
    raw = store.encode(batch)
    require(len(raw) <= core.MAX_TEXT_BYTES, "Batch exceeds 16 MiB")
    with _transaction(path, writing=True) as conn:
        state, receipt = _scan(conn, request=raw)
        if receipt is None:
            state.apply(decode(raw.decode("ascii")), raw)
            conn.execute("INSERT INTO batches VALUES (?,?,?)", (state.count, state.head, raw))
            receipt = state.receipt
    return receipt


def status(path, *, expected_head=None):
    """Verify the complete chain. Compare the result with independently saved receipts."""
    with _transaction(path) as conn:
        state, _ = _scan(conn)
        if expected_head is not None:
            require(state.head == expected_head, "Inbox head differs from saved receipt")
        return dict(schema=SCHEMA, head=state.head, batches=state.count, events=state.total,
                    as_of_ns=state.gate.watermark if state.gate else None)


def read(path, receipt):
    """Verify through the named receipt and return only that cutoff's fresh events."""
    require(store._digest(receipt) and receipt != START, "Expected a batch receipt digest")
    with _transaction(path) as conn:
        state, rows = _scan(conn, target=receipt)
        return {"receipt": state.receipt, "rows": rows}
