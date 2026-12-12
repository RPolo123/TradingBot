from tradingbot.scanner import parse_signals

W, M = "WALLET1", "MINTX"

def tx(pre_sol, post_sol, pre_tok, post_tok, fee=5000):
    tb = lambda a: [{"owner": W, "mint": M, "uiTokenAmount": {"uiAmount": a}}] if a is not None else []
    return {"transaction": {"message": {"accountKeys": [{"pubkey": W}]}},
            "meta": {"err": None, "fee": fee, "preBalances": [pre_sol], "postBalances": [post_sol],
                     "preTokenBalances": tb(pre_tok), "postTokenBalances": tb(post_tok)}}

def test_buy():
    s = parse_signals(tx(2_000_000_000, 1_000_000_000, None, 1000), W)
    assert len(s) == 1 and s[0].side == "buy" and abs(s[0].sol_amount - 1.0) < 0.01

def test_sell_half():
    s = parse_signals(tx(1_000_000_000, 1_500_000_000, 1000, 500), W)
    assert s[0].side == "sell" and abs(s[0].fraction - 0.5) < 1e-9

def test_failed_tx_ignored():
    t = tx(2_000_000_000, 1_000_000_000, None, 1000); t["meta"]["err"] = {"x": 1}
    assert parse_signals(t, W) == []
