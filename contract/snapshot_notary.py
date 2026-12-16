# v0.2.16
# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
from genlayer import *

import json
from datetime import datetime, timezone

# ---------------------------------------------------------------------------
# SnapshotNotary
#
# Anyone can pin ONE exact sentence ("quote") that is written on a public web
# page. Validators open the page on their own, and the quote is accepted only
# if it really is on the page. Later anybody can re-check the pin:
#   SAME      -> the sentence is still on the page
#   CHANGED   -> the sentence was gone in two checks that were spaced apart
# A page that cannot be opened is never a penalty: it is RETRY_UNREADABLE.
#
# There is no money and no AI guess in this contract. Validators only report
# one of three facts about the page (FOUND / NOT_FOUND / UNREADABLE), so they
# agree whenever they can read the same page.
# ---------------------------------------------------------------------------

FOUND = "FOUND"
NOT_FOUND = "NOT_FOUND"
UNREADABLE = "UNREADABLE"

MAX_URL = 300
MIN_QUOTE = 12
MAX_QUOTE = 240
MAX_PAGE_CHARS = 300000
MIN_PAGE_CHARS = 30
LIST_LIMIT = 20


def _norm(text: str) -> str:
    # Make two texts comparable: same quotes, same dashes, one space, lower case.
    t = text.replace(" ", " ")
    for a, b in (
        ("‘", "'"),
        ("’", "'"),
        ("“", '"'),
        ("”", '"'),
        ("–", "-"),
        ("—", "-"),
        ("−", "-"),
    ):
        t = t.replace(a, b)
    return " ".join(t.lower().split())


def _url_problem(url: str) -> str:
    # Returns "" when the link is acceptable, otherwise a short reason.
    if not isinstance(url, str):
        return "URL_NOT_TEXT"
    if len(url) > MAX_URL or len(url) < 12:
        return "URL_LENGTH"
    for ch in url:
        if ord(ch) <= 32 or ord(ch) == 127 or ch == "\\":
            return "URL_BAD_CHARACTER"
    if not url.startswith("https://"):
        return "URL_MUST_START_WITH_HTTPS"
    rest = url[8:]
    host = rest
    for sep in ("/", "?", "#"):
        host = host.split(sep)[0]
    if host == "":
        return "URL_NO_HOST"
    if "@" in host:
        return "URL_HAS_USER_INFO"
    if ":" in host:
        return "URL_NO_PORTS_OR_IPV6"
    host = host.lower()
    if "." not in host or host.startswith(".") or host.endswith(".") or ".." in host:
        return "URL_BAD_HOST"
    allowed = "abcdefghijklmnopqrstuvwxyz0123456789-."
    for ch in host:
        if ch not in allowed:
            return "URL_BAD_HOST"
    only_numbers = True
    for ch in host:
        if ch not in "0123456789.":
            only_numbers = False
            break
    if only_numbers:
        return "URL_NO_IP_ADDRESS"
    if host == "localhost" or host.endswith(".localhost"):
        return "URL_LOCAL_HOST"
    for bad_end in (".local", ".internal", ".lan", ".home", ".corp", ".intranet", ".arpa"):
        if host.endswith(bad_end):
            return "URL_LOCAL_HOST"
    return ""


def _quote_problem(quote: str) -> str:
    if not isinstance(quote, str):
        return "QUOTE_NOT_TEXT"
    q = quote.strip()
    if "\n" in q or "\r" in q:
        return "QUOTE_MUST_BE_ONE_LINE"
    if len(q) < MIN_QUOTE:
        return "QUOTE_TOO_SHORT"
    if len(q) > MAX_QUOTE:
        return "QUOTE_TOO_LONG"
    if len(_norm(q)) < MIN_QUOTE:
        return "QUOTE_TOO_SHORT"
    return ""


def _read_page_verdict(url: str, quote: str) -> str:
    # Runs on every validator on its own. Returns only FOUND / NOT_FOUND /
    # UNREADABLE so the validators can agree with a plain equality check.
    def look() -> str:
        try:
            page = gl.nondet.web.render(url, mode="text")
        except Exception:
            return UNREADABLE
        if page is None or not isinstance(page, str):
            return UNREADABLE
        page = page[:MAX_PAGE_CHARS]
        flat = _norm(page)
        if len(flat) < MIN_PAGE_CHARS:
            return UNREADABLE
        if _norm(quote) in flat:
            return FOUND
        return NOT_FOUND

    return gl.eq_principle.strict_eq(look)


def _now_iso() -> str:
    try:
        return str(gl.message_raw["datetime"])
    except Exception:
        return ""


def _now_ts() -> int:
    iso = _now_iso()
    if iso == "":
        return 0
    try:
        fixed = iso.replace("Z", "+00:00")
        moment = datetime.fromisoformat(fixed)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        return int(moment.timestamp())
    except Exception:
        return 0


class SnapshotNotary(gl.Contract):
    demo_mode: bool
    cooldown_seconds: u256
    strike_gap_seconds: u256
    next_id: u256
    snapshots: TreeMap[u256, str]
    last_result: TreeMap[str, str]

    def __init__(self, demo_mode: bool):
        self.demo_mode = demo_mode
        if demo_mode:
            # short waits so the Studio tests finish quickly
            self.cooldown_seconds = u256(0)
            self.strike_gap_seconds = u256(120)
        else:
            self.cooldown_seconds = u256(1800)
            self.strike_gap_seconds = u256(21600)
        self.next_id = u256(0)

    # ------------------------------------------------------------------ helpers
    def _load(self, snapshot_id: int) -> dict:
        key = u256(snapshot_id)
        if key in self.snapshots:
            return json.loads(self.snapshots[key])
        raise Exception("NO_SUCH_SNAPSHOT")

    def _save(self, snapshot_id: int, record: dict):
        self.snapshots[u256(snapshot_id)] = json.dumps(record)

    def _sender(self) -> str:
        return str(gl.message.sender_address.as_hex).lower()

    # ------------------------------------------------------------------ writes
    @gl.public.write
    def create_snapshot(self, url: str, quote: str):
        who = self._sender()
        url = url.strip()
        quote = quote.strip()
        problem = _url_problem(url)
        if problem != "":
            raise Exception(problem)
        problem = _quote_problem(quote)
        if problem != "":
            raise Exception(problem)

        verdict = _read_page_verdict(url, quote)
        if verdict == UNREADABLE:
            self.last_result[who] = "RETRY_UNREADABLE"
            return
        if verdict == NOT_FOUND:
            self.last_result[who] = "QUOTE_NOT_FOUND"
            return

        snapshot_id = int(self.next_id)
        now_iso = _now_iso()
        now_ts = _now_ts()
        record = {
            "id": snapshot_id,
            "owner": who,
            "url": url,
            "quote": quote,
            "status": "ACTIVE",
            "created_at": now_iso,
            "created_ts": now_ts,
            "strikes": 0,
            "first_strike_ts": 0,
            "same_count": 0,
            "last_check": "CREATED",
            "last_check_at": now_iso,
            "last_check_ts": now_ts,
            "changed_at": "",
        }
        self._save(snapshot_id, record)
        self.next_id = u256(snapshot_id + 1)
        self.last_result[who] = "CREATED:" + str(snapshot_id)

    @gl.public.write
    def verify_snapshot(self, snapshot_id: int):
        who = self._sender()
        record = self._load(snapshot_id)
        if record["status"] == "ARCHIVED":
            raise Exception("ARCHIVED")
        if record["status"] == "CHANGED":
            raise Exception("ALREADY_CHANGED")

        now_ts = _now_ts()
        now_iso = _now_iso()
        cooldown = int(self.cooldown_seconds)
        if (
            cooldown > 0
            and now_ts > 0
            and record["last_check_ts"] > 0
            and now_ts - record["last_check_ts"] < cooldown
        ):
            raise Exception("TOO_SOON")

        verdict = _read_page_verdict(record["url"], record["quote"])

        if verdict == UNREADABLE:
            # never a penalty, and it does not use up the cooldown
            record["last_check"] = "RETRY_UNREADABLE"
            self._save(snapshot_id, record)
            self.last_result[who] = "RETRY_UNREADABLE"
            return

        if verdict == FOUND:
            record["status"] = "ACTIVE"
            record["strikes"] = 0
            record["first_strike_ts"] = 0
            record["same_count"] = int(record["same_count"]) + 1
            record["last_check"] = "SAME"
        else:
            if int(record["strikes"]) == 0:
                record["strikes"] = 1
                record["status"] = "SUSPECT"
                record["first_strike_ts"] = now_ts
                record["last_check"] = "SUSPECT_STRIKE_1"
            else:
                gap = int(self.strike_gap_seconds)
                first = int(record["first_strike_ts"])
                if now_ts > 0 and first > 0 and now_ts - first < gap:
                    # second look came too early: it does not count
                    record["last_check"] = "SUSPECT_WAIT_BEFORE_SECOND_CHECK"
                    self._save(snapshot_id, record)
                    self.last_result[who] = "SUSPECT_WAIT_BEFORE_SECOND_CHECK"
                    return
                record["strikes"] = 2
                record["status"] = "CHANGED"
                record["changed_at"] = now_iso
                record["last_check"] = "CHANGED"

        record["last_check_at"] = now_iso
        record["last_check_ts"] = now_ts
        self._save(snapshot_id, record)
        self.last_result[who] = record["last_check"]

    @gl.public.write
    def archive_snapshot(self, snapshot_id: int):
        who = self._sender()
        record = self._load(snapshot_id)
        if record["owner"] != who:
            raise Exception("ONLY_OWNER")
        if record["status"] == "CHANGED":
            raise Exception("ALREADY_CHANGED")
        record["status"] = "ARCHIVED"
        record["last_check"] = "ARCHIVED"
        self._save(snapshot_id, record)
        self.last_result[who] = "ARCHIVED"

    # ------------------------------------------------------------------ views
    @gl.public.view
    def get_snapshot(self, snapshot_id: int) -> str:
        key = u256(snapshot_id)
        if key in self.snapshots:
            return self.snapshots[key]
        return ""

    @gl.public.view
    def get_count(self) -> int:
        return int(self.next_id)

    @gl.public.view
    def get_last_result(self, address: str) -> str:
        key = address.strip().lower()
        if key in self.last_result:
            return self.last_result[key]
        return ""

    @gl.public.view
    def get_config(self) -> str:
        return json.dumps(
            {
                "demo_mode": bool(self.demo_mode),
                "cooldown_seconds": int(self.cooldown_seconds),
                "strike_gap_seconds": int(self.strike_gap_seconds),
            }
        )

    @gl.public.view
    def list_snapshots(self, start: int, limit: int) -> str:
        total = int(self.next_id)
        if limit > LIST_LIMIT:
            limit = LIST_LIMIT
        if limit < 1:
            limit = 1
        if start < 0:
            start = 0
        out = []
        i = start
        while i < total and len(out) < limit:
            key = u256(i)
            if key in self.snapshots:
                out.append(json.loads(self.snapshots[key]))
            i += 1
        return json.dumps(out)

    @gl.public.view
    def is_in_force(self, snapshot_id: int) -> bool:
        key = u256(snapshot_id)
        if key in self.snapshots:
            rec = json.loads(self.snapshots[key])
            return rec["status"] in ("ACTIVE", "SUSPECT")
        return False
