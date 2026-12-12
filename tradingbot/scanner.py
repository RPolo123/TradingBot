"""Scans tracked wallets for new swaps and turns them into BUY/SELL signals."""
from dataclasses import dataclass
import httpx

WSOL = "So11111111111111111111111111111111111111112"
LAMPORTS = 1_000_000_000


@dataclass
class Signal:
    wallet: str
    side: str          # "buy" | "sell"
    mint: str
    sol_amount: float  # SOL spent (buy) or received (sell) by the wallet
    fraction: float    # sells: fraction of wallet's balance sold (0-1); buys: 1
    signature: str


def parse_signals(tx: dict, wallet: str, signature: str = "") -> list[Signal]:
    """Derive swap signals for `wallet` from a jsonParsed transaction."""
    if not tx or not tx.get("meta") or tx["meta"].get("err"):
        return []
    meta = tx["meta"]
    keys = [k["pubkey"] if isinstance(k, dict) else k
            for k in tx["transaction"]["message"]["accountKeys"]]
    if wallet not in keys:
        return []
    i = keys.index(wallet)
    # SOL delta, ignoring the tx fee when the wallet is fee payer
    sol_delta = (meta["postBalances"][i] - meta["preBalances"][i]) / LAMPORTS
    if i == 0:
        sol_delta += meta.get("fee", 0) / LAMPORTS

    def bal(entries):
        out = {}
        for b in entries or []:
            if b.get("owner") == wallet:
                out[b["mint"]] = float(b["uiTokenAmount"].get("uiAmount") or 0)
        return out

    pre, post = bal(meta.get("preTokenBalances")), bal(meta.get("postTokenBalances"))
    signals = []
    for mint in set(pre) | set(post):
        if mint == WSOL:
            continue
        d = post.get(mint, 0) - pre.get(mint, 0)
        if d > 0 and sol_delta < -0.001:
            signals.append(Signal(wallet, "buy", mint, -sol_delta, 1.0, signature))
        elif d < 0 and sol_delta > 0.001:
            frac = min(1.0, -d / pre[mint]) if pre.get(mint) else 1.0
            signals.append(Signal(wallet, "sell", mint, sol_delta, frac, signature))
    return signals


class Scanner:
    def __init__(self, rpc_url: str, wallets: list[str], seen: dict[str, str] | None = None):
        self.rpc = rpc_url
        self.wallets = wallets
        self.last_sig = dict(seen or {})   # wallet -> newest processed signature
        self.client = httpx.Client(timeout=20)

    def _call(self, method, params):
        r = self.client.post(self.rpc, json={"jsonrpc": "2.0", "id": 1,
                                             "method": method, "params": params})
        r.raise_for_status()
        j = r.json()
        if "error" in j:
            raise RuntimeError(j["error"])
        return j["result"]

    def poll(self) -> list[Signal]:
        out: list[Signal] = []
        for w in self.wallets:
            try:
                out += self._poll_wallet(w)
            except Exception as e:
                print(f"error on {w[:6]}...: {e}")
        return out

    def _poll_wallet(self, w: str) -> list[Signal]:
        out: list[Signal] = []
        opts = {"limit": 20}
        first_run = w not in self.last_sig
        if not first_run:
            opts["until"] = self.last_sig[w]
        sigs = self._call("getSignaturesForAddress", [w, opts])
        if not sigs:
            return out
        self.last_sig[w] = sigs[0]["signature"]
        if first_run:
            return out  # baseline only: never copy historical trades
        for s in reversed(sigs):  # oldest first
            if s.get("err"):
                continue
            tx = self._call("getTransaction", [s["signature"], {
                "encoding": "jsonParsed", "maxSupportedTransactionVersion": 0}])
            out += parse_signals(tx, w, s["signature"])
        return out
