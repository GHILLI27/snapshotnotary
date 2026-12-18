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

# ================================================================ v2: complete-sentence rule
d = mod.SnapshotNotary(True)
P = "https://pages.example.org/"


def put(name, text):
    _Web.pages[P + name] = text
    return P + name


def try_create(inst, name, text, quote):
    url = put(name, text)
    before = inst.get_count()
    inst.create_snapshot(url, quote)
    return inst.get_last_result(me), inst.get_count() - before


# 1. the steward's case: "Sale is final." must NOT match "The resale is final."
r, added = try_create(d, "resale-short", "The resale is final.", "Sale is final.")
check("steward case (short page): not filed", r == "QUOTE_NOT_FOUND" and added == 0)
r, added = try_create(
    d, "resale-long", "Our store policy page. The resale is final. Contact us for any other question.", "Sale is final."
)
check("steward case (long page): not filed", r == "QUOTE_NOT_FOUND" and added == 0)
r, added = try_create(d, "sale", "Our store policy page. Sale is final. Contact us for any other question.", "Sale is final.")
check("real 'Sale is final.' sentence: filed", r.startswith("CREATED:") and added == 1)
r, added = try_create(d, "sale-nopunct", "Our store policy page.\nSale is final.\nThanks.", "Sale is final")
check("quote without end dot matches the sentence", r.startswith("CREATED:") and added == 1)

# 2. pieces of sentences and parts of words are rejected
FULL = "Team tokens are locked for two years."
r, added = try_create(d, "longer", "Roadmap. Team tokens are locked for two years only if the audit passes. Thanks.", FULL)
check("start of a longer sentence: not filed", r == "QUOTE_NOT_FOUND" and added == 0)
r, added = try_create(d, "tail", "Roadmap. All team tokens are locked for two years. Thanks for reading.", FULL)
check("end of a longer sentence: not filed", r == "QUOTE_NOT_FOUND" and added == 0)
r, added = try_create(d, "middle", "Roadmap. Note that team tokens are locked for two years, they say. Thanks.", FULL)
check("middle of a sentence: not filed", r == "QUOTE_NOT_FOUND" and added == 0)
r, added = try_create(d, "quoted", 'Critics say: "Team tokens are locked for two years." but we disagree with them.', FULL)
check("sentence only inside someone else's quote: not filed", r == "QUOTE_NOT_FOUND" and added == 0)

# 3. legitimate layouts still work
r, added = try_create(d, "bullet", "Tokenomics\n- Team tokens are locked for two years.\n- Public sale in March.", FULL)
check("bullet line is accepted", r.startswith("CREATED:") and added == 1)
r, added = try_create(d, "wrapped", "Tokenomics\nTeam tokens are locked\nfor two years.\nPublic sale in March.", FULL)
check("sentence wrapped over lines is accepted", r.startswith("CREATED:") and added == 1)
r, added = try_create(d, "heading", "Tokenomics overview\nTeam tokens are locked for two years.", FULL)
check("heading without dot above is fine", r.startswith("CREATED:") and added == 1)
r, added = try_create(
    d, "twosent", "Tokenomics. Team tokens are locked. They cannot be sold. Public sale in March.", "Team tokens are locked. They cannot be sold."
)
check("two complete sentences in a row are accepted", r.startswith("CREATED:") and added == 1)
r, added = try_create(
    d, "abbrev", "Tokenomics. Tokens (e.g. team tokens) are locked for two years. More text follows here.", "Tokens (e.g. team tokens) are locked for two years."
)
check("abbreviation inside the sentence is accepted", r.startswith("CREATED:") and added == 1)
r, added = try_create(d, "curly", "Refunds. We don\u2019t refund sales. Thank you for shopping with us.", "We don't refund sales.")
check("curly apostrophe is accepted", r.startswith("CREATED:") and added == 1)
r, added = try_create(d, "caps", "REFUNDS\nWE DO NOT REFUND SALES.\nTHANK YOU FOR SHOPPING WITH US", "We do not refund sales.")
check("upper/lower case does not matter", r.startswith("CREATED:") and added == 1)
r, added = try_create(d, "decimal", "Rates. Fees are 2.5 percent on every sale. Thanks for reading.", "Fees are 2.5 percent on every sale.")
check("decimal numbers do not split a sentence", r.startswith("CREATED:") and added == 1)

# 4. error pages are never "changed"
r, added = try_create(d, "err403", "403 Forbidden - Access denied. Please contact the site owner for help.", FULL)
check("403 page on create -> unreadable", r == "RETRY_UNREADABLE" and added == 0)
r, added = try_create(d, "cf", "Just a moment... Checking your browser before accessing the site.", FULL)
check("bot-check page on create -> unreadable", r == "RETRY_UNREADABLE" and added == 0)
r, added = try_create(d, "e404", "404 - page not found. The page you are looking for does not exist anymore.", FULL)
check("a real 404 page is NOT_FOUND (promise page gone)", r == "QUOTE_NOT_FOUND" and added == 0)

before = d.get_count()
url_e = put("watch", "Tokenomics. Team tokens are locked for two years. Thanks for reading.")
d.create_snapshot(url_e, FULL)
wid = before
check("watch pin filed", d.get_last_result(me) == "CREATED:" + str(wid))
_Web.pages[url_e] = "503 Service Unavailable. The service is temporarily unavailable, please try later."
d.verify_snapshot(wid)
check(
    "503 page while checking: no strike",
    d.get_last_result(me) == "RETRY_UNREADABLE" and '"strikes": 0' in d.get_snapshot(wid) and '"status": "ACTIVE"' in d.get_snapshot(wid),
)
_Web.pages[url_e] = "Access denied. Your request was blocked by the website firewall rules."
d.verify_snapshot(wid)
check("firewall page while checking: no strike", '"strikes": 0' in d.get_snapshot(wid))
_Web.pages[url_e] = "Tokenomics. Team tokens now unlock after six months. Thanks for reading."
d.verify_snapshot(wid)
check("real edit is still caught (strike 1)", d.get_last_result(me) == "SUSPECT_STRIKE_1")
_Web.pages[url_e] = "Tokenomics. Team tokens are locked for two years only if the audit passes. Thanks."
NOW[0] += timedelta(seconds=130)
d.verify_snapshot(wid)
check("sentence turned into a longer one counts as changed", d.get_last_result(me) == "CHANGED")

# 5. the same person cannot file the same pin twice; owner limit
e = mod.SnapshotNotary(True)
url_d = put("dupe", "Policy page. Refunds are paid within seven days. Thanks for reading our policy.")
e.create_snapshot(url_d, "Refunds are paid within seven days.")
check("first filing", e.get_last_result(me) == "CREATED:0")
e.create_snapshot(url_d, "refunds are paid within seven days")
check("same page + sentence again -> already filed", e.get_last_result(me) == "ALREADY_FILED:0" and e.get_count() == 1)
e.archive_snapshot(0)
e.create_snapshot(url_d, "Refunds are paid within seven days.")
check("after archive it can be filed again", e.get_last_result(me) == "CREATED:1")

mod.MAX_OWNER_FOLDERS = 3
f = mod.SnapshotNotary(True)
url_f = put("many", "Page. Sentence number one is here. Sentence number two is here. Sentence number three is here. Sentence number four is here.")
for word in ("one", "two", "three"):
    f.create_snapshot(url_f, "Sentence number " + word + " is here.")
check("three folders filed", f.get_count() == 3)
check("fourth folder refused", raises(lambda: f.create_snapshot(url_f, "Sentence number four is here."), "TOO_MANY_FOLDERS"))
mod.MAX_OWNER_FOLDERS = 100

# 6. a page that stays unreachable stops counting as in force (live timing), and recovers
g = mod.SnapshotNotary(False)
url_g = put("long", "Policy page. Refunds are paid within seven days. Thanks for reading our policy.")
g.create_snapshot(url_g, "Refunds are paid within seven days.")
check("live pin filed", g.get_last_result(me) == "CREATED:0" and g.is_in_force(0) is True)
_Web.pages[url_g] = Exception("down")
NOW[0] += timedelta(seconds=1900)
g.verify_snapshot(0)
g.verify_snapshot(0)  # same moment: must not count twice
check("rapid unreadable checks count once", '"unreadable_streak": 1' in g.get_snapshot(0))
for _ in range(4):
    NOW[0] += timedelta(seconds=1900)
    g.verify_snapshot(0)
check("5 spaced unreadable checks -> not in force", '"unreadable_streak": 5' in g.get_snapshot(0) and g.is_in_force(0) is False)
check("still no strike and not changed", '"strikes": 0' in g.get_snapshot(0) and '"status": "ACTIVE"' in g.get_snapshot(0))
_Web.pages[url_g] = "Policy page. Refunds are paid within seven days. Thanks for reading our policy."
NOW[0] += timedelta(seconds=1900)
g.verify_snapshot(0)
check("page back -> SAME and in force again", g.get_last_result(me) == "SAME" and g.is_in_force(0) is True and '"unreadable_streak": 0' in g.get_snapshot(0))

# 7. a very large page does not make the check slow
import time

big = ("Lorem ipsum dolor sit amet consectetur. " * 3000) + "Refunds are paid within seven days. " + ("More filler text goes here. " * 1000)
url_b = put("big", big)
t0 = time.time()
h = mod.SnapshotNotary(True)
h.create_snapshot(url_b, "Refunds are paid within seven days.")
check("big page (200k chars) is quick and found", h.get_last_result(me) == "CREATED:0" and time.time() - t0 < 5)
t0 = time.time()
h.create_snapshot(url_b, "Refunds are paid within eight days.")
check("big page, sentence missing, is quick", h.get_last_result(me) == "QUOTE_NOT_FOUND" and time.time() - t0 < 5)

print("\nALL", PASS, "CHECKS PASSED")
