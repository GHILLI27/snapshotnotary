// Snapshot Notary - website logic.
// genlayer-js 2.1.0 is bundled in vendor/genlayer.bundle.js (no build step needed).
const MOCK = new URLSearchParams(location.search).has("mock");
const lib = MOCK ? await import("./mock.js") : await import("./vendor/genlayer.bundle.js");
const { createClient, studionet } = lib;

const CFG = window.SN_CONFIG || {};
const $ = (id) => document.getElementById(id);

// ------------------------------------------------------------------ text maps
const CREATE_TEXT = {
  QUOTE_NOT_FOUND: ["bad", "Validators did not find that whole paragraph on the page. Copy the full paragraph exactly as it is written there."],
  RETRY_UNREADABLE: ["bad", "The page could not be opened. Nothing was filed. Try again in a few minutes."],
};
const ERROR_TEXT = {
  TOO_SOON: "This folder was checked a moment ago. Wait a little and press Check now again.",
  ALREADY_CHANGED: "This folder is already marked CHANGED. It stays that way as the record.",
  ARCHIVED: "This folder is archived.",
  ONLY_OWNER: "Only the person who filed this folder can archive it.",
  NO_SUCH_SNAPSHOT: "That folder does not exist.",
  URL_MUST_START_WITH_HTTPS: "The link must start with https://",
  URL_NO_PORTS_OR_IPV6: "Links with a port number are not accepted.",
  URL_NO_IP_ADDRESS: "Use a normal website name, not an IP address.",
  URL_LOCAL_HOST: "Private or local addresses are not accepted.",
  URL_HAS_USER_INFO: "Links that contain a user name are not accepted.",
  URL_BAD_HOST: "That website name does not look right.",
  URL_BAD_CHARACTER: "The link has a space or a character that is not allowed.",
  URL_LENGTH: "The link is too short or too long.",
  QUOTE_TOO_SHORT: "The paragraph is too short. Use at least 12 characters.",
  QUOTE_TOO_LONG: "The paragraph is too long. Use at most 240 characters.",
  QUOTE_MUST_BE_ONE_LINE: "The paragraph must be pasted as one line.",
  TOO_MANY_FOLDERS: "You have reached the limit of 100 folders for one wallet.",
};
const STAMPS = {
  SAME: ["same", "SAME", "paragraph is still on the page"],
  CHANGED: ["changed", "CHANGED", "paragraph is gone, checked twice"],
  SUSPECT_STRIKE_1: ["wait", "MISSING", "not found once - check again later"],
  SUSPECT_WAIT_BEFORE_SECOND_CHECK: ["wait", "TOO EARLY", "wait longer before the second check"],
  RETRY_UNREADABLE: ["retry", "PAGE CLOSED", "page could not be opened - no penalty"],
  ARCHIVED: ["retry", "ARCHIVED", "folder closed by its owner"],
};

// ------------------------------------------------------------------ state
let mode = CFG.start === "live" ? "live" : "demo";
let account = "";
let writer = null;
let reader = null;
let chosenProvider = null;
let walletInfo = [];
let folders = [];
let openId = null;
let busy = false;

const contractAddress = () => {
  const a = MOCK ? CFG[mode] || "0x0000000000000000000000000000000000000001" : CFG[mode];
  return a && /^0x[0-9a-fA-F]{40}$/.test(a) ? a : "";
};

// ------------------------------------------------------------------ timer box (top right square)
const tx = {
  box: $("txbox"), time: $("txtime"), label: $("txlabel"), t0: 0, iv: null, hideT: null,
  start(text) {
    clearTimeout(this.hideT);
    this.t0 = Date.now();
    this.box.hidden = false;
    this.box.dataset.state = "running";
    this.label.textContent = text;
    this.time.textContent = "00:00";
    clearInterval(this.iv);
    this.iv = setInterval(() => {
      const s = Math.floor((Date.now() - this.t0) / 1000);
      this.time.textContent = String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0");
    }, 250);
  },
  phase(text) { this.label.textContent = text; },
  success() {
    clearInterval(this.iv);
    this.box.dataset.state = "success";
    this.label.textContent = "Transaction Success";
    this.hideT = setTimeout(() => this.hide(), 12000);
  },
  fail(text) {
    clearInterval(this.iv);
    this.box.dataset.state = "fail";
    this.label.textContent = text || "Transaction failed";
  },
  hide() { clearInterval(this.iv); this.box.hidden = true; },
};
$("txclose").addEventListener("click", () => tx.hide());

// ------------------------------------------------------------------ helpers
const safe = (o) => JSON.stringify(o, (_, v) => (typeof v === "bigint" ? v.toString() : v)) || "";
const short = (a) => (a ? a.slice(0, 6) + "..." + a.slice(-4) : "");
const when = (iso) => {
  if (!iso) return "time not recorded";
  const d = new Date(iso);
  return isNaN(d) ? iso : d.toLocaleString();
};
const hostOf = (u) => { try { return new URL(u).hostname; } catch { return u; } };
function errorFromText(text) {
  for (const code of Object.keys(ERROR_TEXT)) if (text.includes(code)) return ERROR_TEXT[code];
  return "";
}
function setMsg(el, kind, text) {
  el.className = "msg" + (kind ? " " + kind : "");
  el.textContent = text || "";
}

// ------------------------------------------------------------------ chain access
function makeReader() { reader = createClient({ chain: studionet }); }
async function read(fn, args = []) {
  return reader.readContract({ address: contractAddress(), functionName: fn, args });
}

async function sendTx(fn, args, startText) {
  const address = contractAddress();
  tx.start(startText || "Preparing");
  try {
    const est = await writer.estimateTransactionFeesForWrite({ address, functionName: fn, args });
    tx.phase("Preparing");
    const hash = await writer.writeContract({
      address, functionName: fn, args,
      fees: { distribution: est.distribution, feeValue: est.feeValue },
    });
    tx.phase("Validators are reading the page");
    const rec = await reader.waitForTransactionReceipt({ hash, waitUntil: "decided", interval: 3000, retries: 200 });
    const status = String(rec.statusName || rec.status || "");
    const text = safe(rec);
    if (/UNDETERMINED|TIMEOUT|CANCELED/i.test(status)) {
      tx.fail("Validators did not agree");
      throw new Error("Validators did not agree this time. Wait a minute and try again.");
    }
    const exec = String(rec.txExecutionResultName || rec.txExecutionResult || "");
    if (/ERROR/i.test(exec) || /FINISHED_WITH_ERROR/.test(text)) {
      const nice = errorFromText(text);
      tx.fail("Transaction failed");
      throw new Error(nice || "The contract refused this request.");
    }
    tx.success();
    return rec;
  } catch (e) {
    if (tx.box.dataset.state !== "fail") tx.fail(userRejected(e) ? "Cancelled in wallet" : "Transaction failed");
    if (userRejected(e)) throw new Error("You cancelled the request in your wallet.");
    const nice = errorFromText(String(e && (e.message || e)));
    throw new Error(nice || (e && e.message) || "Something went wrong.");
  }
}
const userRejected = (e) => e && (e.code === 4001 || /user rejected|denied|cancel/i.test(String(e.message || e)));

// ------------------------------------------------------------------ wallet
function discoverWallets() {
  const seen = new Map();
  window.addEventListener("eip6963:announceProvider", (ev) => {
    if (ev.detail && ev.detail.info) seen.set(ev.detail.info.uuid, ev.detail);
    walletInfo = [...seen.values()];
  });
  window.dispatchEvent(new Event("eip6963:requestProvider"));
}
function walletChoices() {
  if (MOCK) {
    return [{ info: { name: "Demo wallet (preview)", icon: "" }, provider: lib.mockProvider }];
  }
  if (walletInfo.length) return walletInfo;
  if (window.ethereum) return [{ info: { name: "Browser wallet", icon: "" }, provider: window.ethereum }];
  return [];
}
function showWalletList() {
  const items = walletChoices();
  const box = $("wl-items");
  box.textContent = "";
  if (!items.length) {
    const p = document.createElement("p");
    p.textContent = "No wallet found in this browser. Install MetaMask or Rabby, then reload this page.";
    box.appendChild(p);
  }
  for (const w of items) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "wl-item";
    if (w.info.icon) { const im = document.createElement("img"); im.src = w.info.icon; im.alt = ""; b.appendChild(im); }
    const sp = document.createElement("span");
    sp.textContent = w.info.name;
    b.appendChild(sp);
    b.addEventListener("click", () => connectWith(w));
    box.appendChild(b);
  }
  $("walletlist").hidden = false;
}
async function connectWith(w) {
  $("walletlist").hidden = true;
  try {
    const accounts = await w.provider.request({ method: "eth_requestAccounts" });
    account = accounts[0];
    chosenProvider = w.provider;
    if (!MOCK) await ensureChain(w.provider);
    writer = createClient({ chain: studionet, account, provider: w.provider });
    $("connect").textContent = short(account);
    w.provider.on && w.provider.on("accountsChanged", () => location.reload());
    render();
  } catch (e) {
    tx.start("Wallet");
    tx.fail(userRejected(e) ? "Cancelled in wallet" : "Could not connect");
  }
}
async function ensureChain(provider) {
  const hex = "0x" + studionet.id.toString(16);
  try {
    await provider.request({ method: "wallet_switchEthereumChain", params: [{ chainId: hex }] });
  } catch (e) {
    await provider.request({
      method: "wallet_addEthereumChain",
      params: [{
        chainId: hex,
        chainName: studionet.name,
        rpcUrls: studionet.rpcUrls.default.http,
        nativeCurrency: studionet.nativeCurrency,
        blockExplorerUrls: studionet.blockExplorers ? [studionet.blockExplorers.default.url] : [],
      }],
    });
  }
}
async function needWallet(msgEl) {
  if (writer) return true;
  setMsg(msgEl, "bad", "Connect your wallet first (top right).");
  showWalletList();
  return false;
}

// ------------------------------------------------------------------ loading folders
async function loadFolders() {
  $("noaddr").hidden = !!contractAddress();
  $("empty").hidden = true;
  if (!contractAddress()) { folders = []; renderFolders(); return; }
  try {
    const count = Number(await read("get_count"));
    const from = Math.max(0, count - 24);
    const list = [];
    for (let i = count - 1; i >= from; i--) {
      const raw = await read("get_snapshot", [i]);
      if (raw) list.push(JSON.parse(raw));
    }
    folders = list;
    $("empty").hidden = folders.length > 0;
  } catch (e) {
    folders = [];
    $("empty").hidden = false;
    $("empty").textContent = "Could not read the contract right now. Press Refresh in a moment.";
  }
  renderFolders();
}

function renderFolders() {
  const wrap = $("folders");
  wrap.textContent = "";
  folders.forEach((f, idx) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "folder";
    b.dataset.status = f.status;
    b.style.setProperty("--tab-x", [10, 64, 118][idx % 3] + "px");
    b.setAttribute("aria-label", "Open folder " + f.id + " for " + hostOf(f.url));
    const tab = document.createElement("span"); tab.className = "tab"; tab.textContent = "Folder " + f.id;
    const clip = document.createElement("span"); clip.className = "clip";
    const sheets = document.createElement("span"); sheets.className = "sheets";
    const face = document.createElement("span"); face.className = "face";
    const host = document.createElement("span"); host.className = "host"; host.textContent = hostOf(f.url);
    const q = document.createElement("p"); q.className = "q"; q.textContent = "“" + f.quote + "”";
    const foot = document.createElement("span"); foot.className = "foot";
    const l = document.createElement("span"); l.textContent = f.status === "ACTIVE" ? "In force" : f.status.charAt(0) + f.status.slice(1).toLowerCase();
    const r = document.createElement("span"); r.textContent = f.same_count + " x SAME";
    foot.append(l, r);
    face.append(host, q, foot);
    b.append(tab, clip, sheets, face);
    b.addEventListener("click", () => openFolder(f.id));
    wrap.appendChild(b);
  });
}

// ------------------------------------------------------------------ opened folder
function selectPaper(id) {
  document.querySelectorAll(".paper-tab").forEach((t) => t.setAttribute("aria-selected", String(t.dataset.p === id)));
  ["p1", "p2", "p3"].forEach((p) => ($(p).hidden = p !== id));
}
function fillOpen(f) {
  $("fo-title").textContent = "Folder " + f.id + " - " + hostOf(f.url);
  const st = $("fo-status"); st.textContent = f.status; st.dataset.s = f.status;
  $("fo-url").textContent = f.url;
  $("fo-quote").textContent = f.quote;
  $("fo-created").textContent = when(f.created_at);
  $("fo-owner").textContent = f.owner;
  $("fo-same").textContent = String(f.same_count);
  $("fo-last").textContent = (f.last_check || "").replaceAll("_", " ").toLowerCase() + (f.last_check_at ? " (" + when(f.last_check_at) + ")" : "");
  const ch = f.status === "CHANGED";
  $("fo-changed-k").hidden = !ch; $("fo-changed").hidden = !ch;
  $("fo-changed").textContent = when(f.changed_at);
  const final = f.status === "CHANGED" || f.status === "ARCHIVED";
  $("fo-check").disabled = final;
  const gone = Number(f.unreachable_streak || f.unreadable_streak || 0);
  $("fo-plain").textContent = (!final && gone >= 5)
    ? "The page could not be opened in the last " + gone + " checks. It is not counted as in force until a check finds the paragraph again."
    : final
    ? "This folder is closed. It cannot be checked again, and it stays on record."
    : f.status === "SUSPECT"
      ? "The paragraph was missing once. A second check, after the waiting time, decides if it is CHANGED."
      : "Validators will open the page again and look for the paragraph.";
  $("fo-archive").hidden = !(account && account.toLowerCase() === f.owner && !final);
}
function openFolder(id) {
  const f = folders.find((x) => x.id === id);
  if (!f) return;
  openId = id;
  fillOpen(f);
  selectPaper("p1");
  setMsg($("fo-msg"), "", "");
  const s = $("stamp"); s.className = "stamp"; s.textContent = "";
  $("opened").hidden = false;
  $("fo-close").focus();
}
function closeFolder() { $("opened").hidden = true; openId = null; }
function showStamp(code) {
  const info = STAMPS[code];
  const s = $("stamp");
  s.className = "stamp";
  s.textContent = "";
  if (!info) return;
  const big = document.createElement("span"); big.textContent = info[1];
  const small = document.createElement("small"); small.textContent = info[2];
  s.append(big, small);
  void s.offsetWidth;
  s.className = "stamp show " + info[0];
}

async function refreshOne(id) {
  const raw = await read("get_snapshot", [id]);
  if (!raw) return;
  const rec = JSON.parse(raw);
  const i = folders.findIndex((x) => x.id === id);
  if (i >= 0) folders[i] = rec; else folders.unshift(rec);
  return rec;
}

async function doCheck() {
  if (busy) return;
  const msg = $("fo-msg");
  if (!(await needWallet(msg))) return;
  busy = true;
  setMsg(msg, "", "");
  $("fo-check").disabled = true;
  $("folder-open").classList.add("reading");
  selectPaper("p3");
  const id = openId;
  try {
    await sendTx("verify_snapshot", [id], "Preparing");
    const result = String(await read("get_last_result", [account]));
    const rec = await refreshOne(id);
    showStamp(result);
    if (rec) fillOpen(rec);
    renderFolders();
    const info = STAMPS[result];
    setMsg(msg, result === "SAME" ? "good" : "", info ? info[2].charAt(0).toUpperCase() + info[2].slice(1) + "." : "Done.");
  } catch (e) {
    setMsg(msg, "bad", e.message);
  } finally {
    busy = false;
    $("folder-open").classList.remove("reading");
    const f = folders.find((x) => x.id === id);
    if (f) fillOpen(f);
  }
}

async function doArchive() {
  if (busy) return;
  const msg = $("fo-msg");
  if (!(await needWallet(msg))) return;
  busy = true;
  try {
    await sendTx("archive_snapshot", [openId], "Preparing");
    const rec = await refreshOne(openId);
    if (rec) fillOpen(rec);
    renderFolders();
    setMsg(msg, "good", "Folder archived.");
    showStamp("ARCHIVED");
  } catch (e) {
    setMsg(msg, "bad", e.message);
  } finally { busy = false; }
}

// ------------------------------------------------------------------ new folder
async function doCreate(ev) {
  ev.preventDefault();
  if (busy) return;
  const msg = $("f-msg");
  if (!contractAddress()) { setMsg(msg, "bad", "The contract address is not set in config.js yet."); return; }
  if (!(await needWallet(msg))) return;
  const url = $("f-url").value.trim();
  const quote = $("f-quote").value.replace(/\s+/g, " ").trim();
  if (!url.startsWith("https://")) { setMsg(msg, "bad", ERROR_TEXT.URL_MUST_START_WITH_HTTPS); return; }
  if (quote.length < 12) { setMsg(msg, "bad", ERROR_TEXT.QUOTE_TOO_SHORT); return; }
  busy = true;
  setMsg(msg, "", "");
  $("f-submit").disabled = true;
  $("newform").classList.add("flap");
  try {
    await sendTx("create_snapshot", [url, quote], "Preparing");
    const result = String(await read("get_last_result", [account]));
    if (result.startsWith("CREATED:")) {
      const id = Number(result.split(":")[1]);
      await refreshOne(id);
      renderFolders();
      $("empty").hidden = true;
      setMsg(msg, "good", "Folder " + id + " is filed. Open it from the cabinet.");
      $("f-quote").value = "";
    } else if (result.startsWith("ALREADY_FILED:")) {
      setMsg(msg, "bad", "You already filed this page and paragraph as folder " + result.split(":")[1] + ". Open it from the cabinet.");
    } else {
      const t = CREATE_TEXT[result];
      setMsg(msg, t ? t[0] : "bad", t ? t[1] : "Nothing was filed (" + result + ").");
    }
  } catch (e) {
    setMsg(msg, "bad", e.message);
  } finally {
    busy = false;
    $("f-submit").disabled = false;
    $("newform").classList.remove("flap");
  }
}

// ------------------------------------------------------------------ wiring
function render() {
  $("mode-demo").setAttribute("aria-pressed", String(mode === "demo"));
  $("mode-live").setAttribute("aria-pressed", String(mode === "live"));
  if (openId !== null) {
    const f = folders.find((x) => x.id === openId);
    if (f) fillOpen(f);
  }
}
function setMode(m) {
  if (busy || m === mode) return;
  mode = m;
  closeFolder();
  render();
  loadFolders();
}

$("mode-demo").addEventListener("click", () => setMode("demo"));
$("mode-live").addEventListener("click", () => setMode("live"));
$("connect").addEventListener("click", () => (account ? null : showWalletList()));
$("wl-cancel").addEventListener("click", () => ($("walletlist").hidden = true));
$("refresh").addEventListener("click", loadFolders);
$("newform").addEventListener("submit", doCreate);
$("fo-close").addEventListener("click", closeFolder);
$("opened-bg").addEventListener("click", closeFolder);
$("fo-check").addEventListener("click", doCheck);
$("fo-archive").addEventListener("click", doArchive);
document.querySelectorAll(".paper-tab").forEach((t) => t.addEventListener("click", () => selectPaper(t.dataset.p)));
document.addEventListener("keydown", (e) => { if (e.key === "Escape") { closeFolder(); $("walletlist").hidden = true; } });

discoverWallets();
makeReader();
render();
loadFolders();
