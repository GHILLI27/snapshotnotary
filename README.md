# Snapshot Notary

File one paragraph from a public web page. Check, later, whether it is still there.

People change promises on web pages after money has come in: a lock-up becomes
"six months", a refund policy disappears, a "no minting" line is edited out.
Screenshots are easy to fake and the page itself no longer shows what it said.
Snapshot Notary turns "the page said X on that day" into an on-chain record that
independent validators agree on, and lets anyone re-check it later.

## How it works

1. **File.** A user gives a page link (`https://...`) and one whole paragraph from it.
   Every validator opens the page on its own and reports one of three facts:
   `FOUND`, `NOT_FOUND`, `UNREADABLE`. If the paragraph is found, a folder is filed
   with the link, the paragraph and the time.
2. **Check.** Anyone can press *Check now* on any folder.
   * `SAME` - the paragraph is still on the page.
   * `SUSPECT_STRIKE_1` - not found once. The folder is only marked `SUSPECT`.
   * `CHANGED` - not found again in a second check, made after a waiting time.
     This is final and stays on record.
   * `RETRY_UNREADABLE` - the page could not be opened. No penalty, no strike.
3. **Use.** Other contracts and apps can call `is_in_force(id)` or read
   `get_snapshot(id)`.

There is no money held, so there is no shared pool to drain. Validators are not asked to
judge meaning: they only report whether a whole paragraph is on a page, so honest
validators agree whenever they can read the same page.

## Why it is built this way (trust and abuse notes)

* Only `https://` links on normal website names. No IP addresses, ports, user names,
  `localhost` or private-looking names (`.local`, `.internal`, ...).
* **Whole paragraphs only (v3).** The page text is cut into paragraphs at blank lines; wrapped
  lines are joined. The pinned text must equal one whole paragraph, after the same clean-up on
  both sides (case, spaces, curly quotes, dashes, one list bullet, one final full stop). A sentence
  taken out of a longer paragraph, the end of a wrapped line, or text after an abbreviation does
  **not** count. 12 to 240 characters. Paragraphs longer than that cannot be pinned, and lists or
  lines with no blank line between them count as one paragraph.
* **What it does not prove:** the record says the paragraph was on the page. It does not judge the
  meaning of the headings or other paragraphs around it.
* Short error pages (403, 429, 5xx, "Access denied", bot checks such as "Just a moment") are
  `RETRY_UNREADABLE`, never a strike. A real "404 page not found" is a missing paragraph.
* The same wallet cannot file the same page + paragraph twice while the first folder is open
  (`ALREADY_FILED:<id>`), and one wallet can file at most 100 folders.
* A page that stays unreachable for 5 checks (spaced by the cooldown) stops counting as in force
  in `is_in_force`, without any strike. The next successful check restores it.
* A single failed look never marks a folder as changed: two misses are needed and the
  second one only counts after a waiting time (demo 2 min, live 6 h).
* A page that cannot be opened (or is almost empty) is `RETRY_UNREADABLE`, never a strike.
* Check cooldown per folder (demo none, live 30 min) stops spam.
* Failed reasons are saved per caller in `get_last_result(address)`, so the website can
  show what happened even when no folder was filed.
* Only the owner can archive a folder, and a `CHANGED` folder can never be archived or reset.

## Contract

`contract/snapshot_notary.py` - constructor argument `demo_mode` (`true` for testing with short
waits, `false` for the live contract).

| Method | Type | What it does |
| --- | --- | --- |
| `create_snapshot(url, quote)` | write | validators read the page; files a folder if the paragraph is found |
| `verify_snapshot(id)` | write | re-check, result `SAME`, `SUSPECT_STRIKE_1`, `CHANGED`, `RETRY_UNREADABLE` |
| `archive_snapshot(id)` | write | owner closes a folder |
| `get_snapshot(id)` | view | JSON record |
| `list_snapshots(start, limit)` | view | JSON list (max 20) |
| `get_count()` | view | number of folders |
| `get_last_result(address)` | view | last result for that caller |
| `is_in_force(id)` | view | true while `ACTIVE` or `SUSPECT` |
| `get_config()` | view | mode, waiting times and limits |

## Website

`snapshotnotary-site/` is plain HTML, CSS and JavaScript (genlayer-js 2.1.0 is bundled in
`vendor/`, no build step). It lists wallets, switches to GenLayer Studio, estimates fees,
sends the transaction, shows a small timer square (top right) while validators work and
**Transaction Success** when it is decided, then reads the result back from the contract.

Open `index.html?mock=1` to preview the design with a pretend contract (no wallet needed).
Paste the two contract addresses into `config.js`.

## Tests

* `python tests/test_logic.py` - offline checks of every rule with a fake runtime (including the `Sale is final.` / `The resale is final.` case and other cut-out pieces).
* `GUIDE_TAMIL.md` - real tests A to F on GenLayer Studio. Evidence goes into `evidence/`.

## Demo pages

`demo_site/` holds a harmless test page whose paragraph can be switched with
`swap.ps1 good` / `swap.ps1 changed`, so SAME and CHANGED can both be proven live.
