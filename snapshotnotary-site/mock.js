// Preview mode: open index.html?mock=1
// A pretend contract that lives only inside this browser tab. It lets you see
// the design, the timer box and the stamps without a wallet or any network.
// Tip words: put "gone" in the sentence to see CHANGED after two checks,
// put "closed" in the link to see "page closed", "wrong" in the sentence to see "not found".
export const studionet = {
  id: 61999,
  name: "Genlayer Studio Network",
  rpcUrls: { default: { http: ["https://studio.genlayer.com/api"] } },
  nativeCurrency: { name: "GEN Token", symbol: "GEN", decimals: 18 },
  blockExplorers: { default: { name: "GenLayer Explorer", url: "https://genlayer-explorer.vercel.app" } },
};

export const mockProvider = {
  async request({ method }) {
    if (method === "eth_requestAccounts") return ["0xaed00d6312a143c0871d9c1fbef1550c8ff14813"];
    return null;
  },
};

const store = { n: 0, snaps: [], last: {}, pending: {} };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const nowIso = () => new Date().toISOString();

function applyWrite(who, fn, args) {
  if (fn === "create_snapshot") {
    const [url, quote] = args;
    if (url.includes("closed")) { store.last[who] = "RETRY_UNREADABLE"; return; }
    if (quote.toLowerCase().includes("wrong")) { store.last[who] = "QUOTE_NOT_FOUND"; return; }
    const id = store.n++;
    store.snaps.push({
      id, owner: who, url, quote, status: "ACTIVE", created_at: nowIso(), created_ts: 1, strikes: 0,
      first_strike_ts: 0, same_count: 0, last_check: "CREATED", last_check_at: nowIso(), last_check_ts: 1, changed_at: "",
    });
    store.last[who] = "CREATED:" + id;
  } else if (fn === "verify_snapshot") {
    const r = store.snaps[args[0]];
    if (r.quote.toLowerCase().includes("gone")) {
      if (r.strikes === 0) { r.strikes = 1; r.status = "SUSPECT"; r.last_check = "SUSPECT_STRIKE_1"; }
      else { r.strikes = 2; r.status = "CHANGED"; r.changed_at = nowIso(); r.last_check = "CHANGED"; }
    } else { r.same_count++; r.last_check = "SAME"; }
    r.last_check_at = nowIso();
    store.last[who] = r.last_check;
  } else if (fn === "archive_snapshot") {
    const r = store.snaps[args[0]];
    r.status = "ARCHIVED"; r.last_check = "ARCHIVED";
    store.last[who] = "ARCHIVED";
  }
}

export function createClient(cfg = {}) {
  const who = String(cfg.account || "").toLowerCase();
  return {
    async readContract({ functionName, args = [] }) {
      await sleep(120);
      if (functionName === "get_count") return store.n;
      if (functionName === "get_snapshot") return store.snaps[args[0]] ? JSON.stringify(store.snaps[args[0]]) : "";
      if (functionName === "get_last_result") return store.last[String(args[0]).toLowerCase()] || "";
      return "";
    },
    async estimateTransactionFeesForWrite() { await sleep(300); return { distribution: {}, feeValue: 0n }; },
    async writeContract({ functionName, args }) {
      await sleep(900);
      const hash = "0x" + Math.random().toString(16).slice(2).padEnd(64, "0");
      store.pending[hash] = { functionName, args };
      return hash;
    },
    async waitForTransactionReceipt({ hash }) {
      await sleep(7000);
      const p = store.pending[hash];
      applyWrite(who || "0xaed00d6312a143c0871d9c1fbef1550c8ff14813", p.functionName, p.args);
      return { statusName: "ACCEPTED", txExecutionResultName: "FINISHED_WITH_RETURN" };
    },
  };
}
