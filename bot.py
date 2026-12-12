"""Dev-wallet copy-trading bot. Run: python bot.py"""
import time, yaml
from pathlib import Path
from tradingbot.scanner import Scanner
from tradingbot.executor import Executor, Portfolio


def load_wallets(path):
    return [l.strip() for l in Path(path).read_text().splitlines()
            if l.strip() and not l.startswith("#")]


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
