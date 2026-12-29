"""Optional, bounded local delivery inbox for one predictor sequence.

Only open trusted Kinet inbox directories. A receipt covers the local SQLite
transaction. A separate application must handle its own external effects.
"""
from concurrent.futures import CancelledError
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


class InboxError(ValueError):
    """Sanitized SQLite failure. No successful receipt can be inferred."""
    def __init__(self, cause):
        code = getattr(cause, "sqlite_errorcode", 0) & 255
        self.code, message = {
            sqlite3.SQLITE_FULL: ("full", "Storage or database quota exhausted"),
            sqlite3.SQLITE_READONLY: ("readonly", "Database or journal is read-only"),
            sqlite3.SQLITE_BUSY: ("busy", "Database busy"),
            sqlite3.SQLITE_LOCKED: ("busy", "Database locked"),
            sqlite3.SQLITE_IOERR: ("io", "Storage I/O failure"),
        }.get(code, ("unavailable", "Inbox unavailable or damaged"))
        super().__init__(f"inbox[{self.code}] {message}. Verify the last receipt before retrying")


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
        raise InboxError(exc) from exc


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


def _verify(state, digest, raw):
    batch = decode(raw.decode("ascii"))
    require(store.encode(batch) == raw, "Noncanonical inbox entry")
    rows = state.apply(batch, raw)
    require(state.head == digest, "Inbox receipt mismatch")
    return rows


def _verified(conn, state):
    for pos, digest, raw in conn.execute("SELECT pos,digest,request FROM batches ORDER BY pos"):
        require(pos == state.count + 1 and type(raw) is bytes, "Missing inbox batch")
        yield raw, _verify(state, digest, raw)


def _scan(conn, *, target=None):
    state = _Prefix()
    for _, rows in _verified(conn, state):
        if target == state.head:
            return state, rows
    require(target is None, "Receipt absent from this inbox")
    return state, None


class _Session:
    """Private verified state. Discard on any error, including an uncertain commit."""
    def __init__(self):
        self.state = _Prefix()
        self.entries = []
        self.receipts = {}

    def remember(self, raw):
        key = store.checksum(raw)
        self.entries.append((self.state.head, key))
        self.receipts[key] = self.state.receipt

    def check_prefix(self, conn, cancel):
        count = 0
        for pos, digest, raw in conn.execute("SELECT pos,digest,request FROM batches ORDER BY pos"):
            _running(cancel)
            require(pos == count + 1 and type(raw) is bytes, "Missing inbox batch")
            if count < len(self.entries):
                # Rehash every stored byte. Reuse decoded state only for an identical prefix.
                require(self.entries[count] == (digest, store.checksum(raw)),
                        "Inbox prefix changed. Reconcile saved receipts")
            else:
                _verify(self.state, digest, raw)
                self.remember(raw)
            count += 1
        require(count == len(self.entries), "Inbox shortened. Reconcile saved receipts")

    def append(self, path, batch, cancel):
        _running(cancel)
        _check(batch)
        raw = store.encode(batch)
        require(len(raw) <= core.MAX_TEXT_BYTES, "Batch exceeds 16 MiB")
        with _transaction(path, writing=True) as conn:
            self.check_prefix(conn, cancel)
            receipt = self.receipts.get(store.checksum(raw))
            if receipt is None:
                self.state.apply(decode(raw.decode("ascii")), raw)
                conn.execute("INSERT INTO batches VALUES (?,?,?)",
                             (self.state.count, self.state.head, raw))
                self.remember(raw)
                receipt = self.state.receipt
            _running(cancel)
        return receipt.copy()


def _running(cancel):
    if cancel is not None and cancel.is_set():
        raise CancelledError("Inbox cancelled before commit")


def commit(path, batch, *, cancel=None):
    """Commit a single request. An exact retry returns its original receipt."""
    return _Session().append(path, batch, cancel)


def commit_stream(path, batches, *, cancel=None):
    """Yield one committed receipt at a time. Stop on the first failure.

    Each batch still supplies its explicit predecessor. No connection or
    transaction remains open while waiting on the input or on the caller.
    """
    session = _Session()
    requests = iter(batches)
    while True:
        _running(cancel)
        try:
            batch = next(requests)
        except StopIteration:
            return
        yield session.append(path, batch, cancel)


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


def reconcile(path, batch, *, anchor=None):
    """Check a saved request without submitting it. Verify the entire snapshot.

    An independent anchor may name any previously confirmed receipt. Absence
    from this snapshot alone cannot establish that a write never happened.
    """
    _check(batch)
    request = store.encode(batch)
    require(len(request) <= core.MAX_TEXT_BYTES, "Batch exceeds 16 MiB")
    previous = batch["previous"]
    state = _Prefix()
    anchored = anchor is None or anchor == START
    result = receipt = None
    with _transaction(path) as conn:
        for raw, _ in _verified(conn, state):
            anchored |= state.head == anchor
            if state.receipt["previous"] == previous:
                if raw == request:
                    result, receipt = "committed", state.receipt
                else:
                    result = "conflict"
        require(anchored, "Saved anchor absent from this inbox")
        head = state.head
        if result is None:
            require(head == previous, "Request predecessor absent from this inbox")
            # Validate a proposed successor on the private in-memory state.
            state.apply(decode(request.decode("ascii")), request)
            result = "absent"
        return dict(schema="kinet.inbox-check/1", status=result, head=head, receipt=receipt)

def _clock_prefix(path, receipt, limit):
    """Verify exactly one prefix in a read transaction. Keep only fresh packets."""
    require(store._digest(receipt) and receipt != START, "Expected a batch receipt digest")
    state = _Prefix()
    packets, delivered = {}, {}
    with _transaction(path) as conn:
        for _, rows in _verified(conn, state):
            require(state.total <= limit, "Clock prefix too large. Start a new segment")
            for event in rows:
                key = event["stream"], event["n"]
                # DeliveryGate adds arrival diagnostics after raw validation.
                # Do not feed its derived flags back as raw source flags.
                packet = {k: event[k] for k in core._PACKET}
                packet["flags"] = [f for f in event["flags"] if f not in ("gap", "late")]
                packets[key] = packet
                delivered[key] = state.count, event["predictor_visible_ns"]
            if state.head == receipt:
                return store.decode(state.identity), state.gate.watermark, packets, delivered
    raise ValueError("Receipt absent from this inbox")
