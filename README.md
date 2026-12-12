# TradingBot – Dev-wallet copy trader (Solana)

Polls a list of wallets, detects their token buys/sells from on-chain transactions,
and mirrors them via Jupiter. **Paper trading by default.**

## Run
    pip install -r requirements.txt
    # add addresses to wallets.txt, tune config.yaml
    python bot.py
    pytest

Trades are logged to `trades.csv`; positions/state persist in `state.json`.

## Going live
Set `live_trading: true` and put a **dedicated, small-funded** keypair JSON (byte array) at `keypair.json`.
Never use your main wallet. Copy-trading dev wallets is very high risk (rugs, front-running, latency).
