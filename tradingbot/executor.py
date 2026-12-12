"""Paper and live (Jupiter) execution."""
import base64, csv, json, time
from pathlib import Path
import httpx
from .scanner import WSOL, LAMPORTS, Signal

JUP = "https://quote-api.jup.ag/v6"


class Portfolio:
    """Tracks positions (mint -> {tokens, cost_sol}) and persists to state.json."""
    def __init__(self, path="state.json"):
        self.path = Path(path)
        self.data = json.loads(self.path.read_text()) if self.path.exists() else {
            "positions": {}, "last_sig": {}}

    def save(self):
        self.path.write_text(json.dumps(self.data, indent=2))

    @property
    def positions(self):
        return self.data["positions"]


def log_trade(row: list, path="trades.csv"):
    new = not Path(path).exists()
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time", "mode", "side", "mint", "sol", "tokens", "wallet", "sig"])
        w.writerow(row)


class Executor:
    def __init__(self, cfg: dict, portfolio: Portfolio):
        self.cfg, self.pf = cfg, portfolio
        self.live = bool(cfg["live_trading"])
        self.http = httpx.Client(timeout=30)
        if self.live:
            from solders.keypair import Keypair
            self.kp = Keypair.from_bytes(bytes(json.loads(Path(cfg["keypair_path"]).read_text())))

    # --- Jupiter helpers (live + price quotes) ---
    def _quote(self, inp, out, amount):
        r = self.http.get(f"{JUP}/quote", params={
            "inputMint": inp, "outputMint": out, "amount": amount,
            "slippageBps": self.cfg["slippage_bps"]})
        r.raise_for_status()
        return r.json()

    def _swap(self, quote):
        from solders.transaction import VersionedTransaction
        r = self.http.post(f"{JUP}/swap", json={
            "quoteResponse": quote, "userPublicKey": str(self.kp.pubkey()),
            "wrapAndUnwrapSol": True})
        r.raise_for_status()
        raw = VersionedTransaction.from_bytes(base64.b64decode(r.json()["swapTransaction"]))
        signed = VersionedTransaction(raw.message, [self.kp])
        rpc = self.http.post(self.cfg["rpc_url"], json={
            "jsonrpc": "2.0", "id": 1, "method": "sendTransaction",
            "params": [base64.b64encode(bytes(signed)).decode(),
                       {"encoding": "base64", "skipPreflight": False}]})
        return rpc.json()

    # --- Copy logic ---
    def handle(self, s: Signal):
        cfg, pos = self.cfg, self.pf.positions
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        mode = "LIVE" if self.live else "PAPER"
        if s.side == "buy":
            if s.mint in pos or len(pos) >= cfg["max_open_positions"]:
                return
            if s.sol_amount < cfg["min_wallet_buy_sol"]:
                return
            sol = cfg["buy_amount_sol"]
            q = self._quote(WSOL, s.mint, int(sol * LAMPORTS))
            tokens = int(q["outAmount"])  # raw units
            if self.live:
                print("  tx:", self._swap(q))
            pos[s.mint] = {"tokens": tokens, "cost_sol": sol}
            log_trade([now, mode, "buy", s.mint, sol, tokens, s.wallet, s.signature])
            print(f"[{mode}] BUY {s.mint} for {sol} SOL (copying {s.wallet[:6]}…)")
        elif s.side == "sell" and cfg["copy_sells"] and s.mint in pos:
            p = pos[s.mint]
            amt = int(p["tokens"] * s.fraction)
            if amt <= 0:
                return
            q = self._quote(s.mint, WSOL, amt)
            got = int(q["outAmount"]) / LAMPORTS
            if self.live:
                print("  tx:", self._swap(q))
            p["tokens"] -= amt
            p["cost_sol"] *= (1 - s.fraction)
            if p["tokens"] <= 0:
                del pos[s.mint]
            log_trade([now, mode, "sell", s.mint, got, amt, s.wallet, s.signature])
            print(f"[{mode}] SELL {s.fraction:.0%} of {s.mint} for ~{got:.4f} SOL")
        self.pf.save()
