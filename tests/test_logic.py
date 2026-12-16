"""
Offline logic test for contract/snapshot_notary.py.
It replaces the GenLayer runtime with a tiny fake so the rules can be
checked on any computer:  python tests/test_logic.py
(This does NOT replace the real Studio tests in GUIDE_TAMIL.md.)
"""
import importlib.util
import os
import sys
import types
from datetime import datetime, timedelta, timezone

# ---------------------------------------------------------------- fake runtime
class _TreeMap(dict):
    def __class_getitem__(cls, item):
        return cls


class _Addr:
    def __init__(self, hex_):
        self.as_hex = hex_


class _Msg:
    sender_address = _Addr("0xAAAA000000000000000000000000000000000001")


class _Web:
    pages = {}

    @staticmethod
    def render(url, mode="text"):
        if url not in _Web.pages:
            raise Exception("network error")
        value = _Web.pages[url]
        if isinstance(value, Exception):
            raise value
        return value


class _Eq:
    @staticmethod
    def strict_eq(fn):
        return fn()


class _Contract:
    # the real runtime creates empty storage maps for every TreeMap field
    def __new__(cls, *a, **k):
        obj = super().__new__(cls)
        for name, ann in getattr(cls, "__annotations__", {}).items():
            if ann is _TreeMap:
                setattr(obj, name, _TreeMap())
        return obj


def _decor(fn):
    return fn


class _Public:
    class _W:
        def __call__(self, fn):
            return fn

    write = _W()
    view = staticmethod(_decor)


NOW = [datetime(2026, 12, 20, 10, 0, 0, tzinfo=timezone.utc)]

gl = types.SimpleNamespace(
    Contract=_Contract,
    public=_Public,
    nondet=types.SimpleNamespace(web=_Web),
    eq_principle=_Eq,
    message=_Msg,
)


class _RawMsg(dict):
    def __getitem__(self, key):
        if key == "datetime":
            return NOW[0].isoformat().replace("+00:00", "Z")
        raise KeyError(key)


gl.message_raw = _RawMsg()

fake = types.ModuleType("genlayer")
fake.gl = gl
fake.u256 = int
fake.TreeMap = _TreeMap
sys.modules["genlayer"] = fake

path = os.path.join(os.path.dirname(__file__), "..", "contract", "snapshot_notary.py")
spec = importlib.util.spec_from_file_location("snapshot_notary", path)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

PASS = 0


def check(name, cond):
    global PASS
    if not cond:
        print("FAIL:", name)
        sys.exit(1)
    PASS += 1
    print("ok  :", name)


def raises(fn, text):
    try:
        fn()
    except Exception as e:  # noqa
        return text in str(e)
    return False


# ---------------------------------------------------------------- url rules
good = "https://example.com/promise"
check("good url", mod._url_problem(good) == "")
for bad, why in [
    ("http://example.com/x", "URL_MUST_START_WITH_HTTPS"),
    ("https://localhost/x", "URL_BAD_HOST"),
    ("https://app.localhost/x", "URL_LOCAL_HOST"),
    ("https://127.0.0.1/x", "URL_NO_IP_ADDRESS"),
    ("https://10.0.0.5/x", "URL_NO_IP_ADDRESS"),
    ("https://example.com:8080/x", "URL_NO_PORTS_OR_IPV6"),
    ("https://user:pw@example.com/x", "URL_HAS_USER_INFO"),
    ("https://[::1]/x", "URL_NO_PORTS_OR_IPV6"),
    ("https://my.server.internal/x", "URL_LOCAL_HOST"),
    ("https://example.com/a b", "URL_BAD_CHARACTER"),
    ("https://exa_mple.com/x", "URL_BAD_HOST"),
    ("https://nodots/x", "URL_BAD_HOST"),
    ("https://example.com\\evil", "URL_BAD_CHARACTER"),
    ("https://" + "a" * 300 + ".com", "URL_LENGTH"),
]:
    check("bad url -> " + why, mod._url_problem(bad) == why)

# ---------------------------------------------------------------- quote rules
check("quote ok", mod._quote_problem("Team tokens are locked for two years.") == "")
check("quote short", mod._quote_problem("too short") == "QUOTE_TOO_SHORT")
check("quote long", mod._quote_problem("x" * 241) == "QUOTE_TOO_LONG")
check("quote multi-line", mod._quote_problem("line one is here\nline two") == "QUOTE_MUST_BE_ONE_LINE")

# ---------------------------------------------------------------- normalising
check("norm quotes/dashes", mod._norm("It’s  a “promise” – ok") == 'it\'s a "promise" - ok')

# ---------------------------------------------------------------- full flow
c = mod.SnapshotNotary(True)
me = _Msg.sender_address.as_hex.lower()
QUOTE = "Team tokens are locked for two years."
PAGE_GOOD = "Our tokenomics page. " + QUOTE + " Thank you for reading our long page about the project."
PAGE_BAD = "Our tokenomics page. Team tokens unlock immediately. Thank you for reading our long page."

_Web.pages[good] = PAGE_GOOD
c.create_snapshot(good, QUOTE)
check("created", c.get_last_result(me) == "CREATED:0" and c.get_count() == 1)
rec = c.get_snapshot(0)
check("record saved", '"status": "ACTIVE"' in rec and '"created_at": "2026-12-20T10:00:00Z"' in rec)
check("is_in_force", c.is_in_force(0) is True)

# quote not on page
c.create_snapshot(good, "This sentence is not written anywhere here.")
check("quote not found", c.get_last_result(me) == "QUOTE_NOT_FOUND" and c.get_count() == 1)

# unreadable page on create
c.create_snapshot("https://nowhere.example.org/x", QUOTE)
check("unreadable create", c.get_last_result(me) == "RETRY_UNREADABLE" and c.get_count() == 1)

# bad input reverts
check("bad url reverts", raises(lambda: c.create_snapshot("http://example.com/x", QUOTE), "URL_MUST_START_WITH_HTTPS"))
check("bad quote reverts", raises(lambda: c.create_snapshot(good, "short"), "QUOTE_TOO_SHORT"))

# verify SAME
c.verify_snapshot(0)
check("SAME", c.get_last_result(me) == "SAME" and '"same_count": 1' in c.get_snapshot(0))

# page unreachable -> no penalty
_Web.pages[good] = Exception("boom")
c.verify_snapshot(0)
check("unreadable no penalty", c.get_last_result(me) == "RETRY_UNREADABLE" and '"strikes": 0' in c.get_snapshot(0))
_Web.pages[good] = "x"  # too short page
c.verify_snapshot(0)
check("tiny page = unreadable", c.get_last_result(me) == "RETRY_UNREADABLE" and '"strikes": 0' in c.get_snapshot(0))

# changed page: strike 1
_Web.pages[good] = PAGE_BAD
c.verify_snapshot(0)
check("strike 1", c.get_last_result(me) == "SUSPECT_STRIKE_1" and c.is_in_force(0) is True)

# second look too early
NOW[0] += timedelta(seconds=30)
c.verify_snapshot(0)
check("second look too early", c.get_last_result(me) == "SUSPECT_WAIT_BEFORE_SECOND_CHECK" and '"strikes": 1' in c.get_snapshot(0))

# page restored in between -> back to ACTIVE
_Web.pages[good] = PAGE_GOOD
NOW[0] += timedelta(seconds=200)
c.verify_snapshot(0)
check("restored -> SAME again", c.get_last_result(me) == "SAME" and '"strikes": 0' in c.get_snapshot(0))

# two real strikes
_Web.pages[good] = PAGE_BAD
c.verify_snapshot(0)
check("strike 1 again", c.get_last_result(me) == "SUSPECT_STRIKE_1")
NOW[0] += timedelta(seconds=130)
c.verify_snapshot(0)
check("CHANGED", c.get_last_result(me) == "CHANGED" and c.is_in_force(0) is False and '"changed_at": "2026-12-20' in c.get_snapshot(0))
check("final after CHANGED", raises(lambda: c.verify_snapshot(0), "ALREADY_CHANGED"))
check("cannot archive CHANGED", raises(lambda: c.archive_snapshot(0), "ALREADY_CHANGED"))

# archive by owner, and not by others
_Web.pages[good] = PAGE_GOOD
c.create_snapshot(good, QUOTE)
check("second snapshot", c.get_last_result(me) == "CREATED:1")
_Msg.sender_address = _Addr("0xBBBB000000000000000000000000000000000002")
check("only owner archives", raises(lambda: c.archive_snapshot(1), "ONLY_OWNER"))
c.verify_snapshot(1)  # anybody can verify
check("anyone can verify", c.get_last_result("0xBBBB000000000000000000000000000000000002") == "SAME")
_Msg.sender_address = _Addr(me)
c.archive_snapshot(1)
check("archived", '"status": "ARCHIVED"' in c.get_snapshot(1) and c.is_in_force(1) is False)
check("archived cannot verify", raises(lambda: c.verify_snapshot(1), "ARCHIVED"))

# missing id
check("no such snapshot", raises(lambda: c.verify_snapshot(99), "NO_SUCH_SNAPSHOT"))
check("view of missing id is empty", c.get_snapshot(99) == "")

# live mode cooldown
live = mod.SnapshotNotary(False)
_Web.pages[good] = PAGE_GOOD
live.create_snapshot(good, QUOTE)
check("live: too soon", raises(lambda: live.verify_snapshot(0), "TOO_SOON"))
NOW[0] += timedelta(seconds=1900)
live.verify_snapshot(0)
check("live: after cooldown", live.get_last_result(me) == "SAME")

# list
out = c.list_snapshots(0, 50)
check("list works", out.startswith("[") and out.count('"id"') == 2)
check("config", '"demo_mode": true' in c.get_config())

print("\nALL", PASS, "CHECKS PASSED")
