"""Dev-wallet copy-trading bot. Run: python bot.py"""
import re, time, yaml
from pathlib import Path
from solders.pubkey import Pubkey
from tradingbot.scanner import Scanner
from tradingbot.executor import Executor, Portfolio


def load_wallets(path):
    """Read valid Solana addresses; report and skip anything else."""
    wallets = []
    for n, line in enumerate(Path(path).read_text(encoding="utf-8-sig").splitlines(), 1):
        line = line.split("#")[0].strip()
        if not line:
            continue
        found = False
        for tok in re.split(r"[\s,;]+", line):
            try:
                Pubkey.from_string(tok)
            except Exception:
                continue
            if tok not in wallets:
                wallets.append(tok)
            found = True
        if not found:
            print(f"wallets.txt line {n}: not a valid address, skipped -> {line[:50]}")
    return wallets


def main():
    cfg = yaml.safe_load(Path("config.yaml").read_text())
    wallets = load_wallets(cfg["wallets_file"])
    if not wallets:
        raise SystemExit("Add dev wallet addresses to wallets.txt first.")
    pf = Portfolio()
    scanner = Scanner(cfg["rpc_url"], wallets, pf.data["last_sig"])
    ex = Executor(cfg, pf)
    print(f"Tracking {len(wallets)} wallet(s) | mode: {'LIVE' if ex.live else 'PAPER'}")
    while True:
        try:
            for sig in scanner.poll():
                print(f"signal: {sig.side} {sig.mint} by {sig.wallet[:6]}… ({sig.sol_amount:.3f} SOL)")
                ex.handle(sig)
            pf.data["last_sig"] = scanner.last_sig
            pf.save()
        except Exception as e:
            print("error:", e)
        time.sleep(cfg["poll_interval_sec"])


if __name__ == "__main__":
    main()
