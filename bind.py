#!/usr/bin/env python3
"""Bind-by-receipt for predicted-crypto-week-02.

Places one far-below-touch resting limit order on BTC-PERP and
writes PREDICTED.json {handle, order, receipt} at the repo root.
Nonce: mf1:<40-char lowercase unpadded RFC4648 base32 of the
first 25 bytes of sha256("makefun predicted bind v1\\n<slug>\\n
<makefunAccountId>\\n<agentId>")>, per make.fun requirements.

CRITICAL (week-01 lesson): the bind body must NOT contain
position_effect. The make.fun verifier excludes that field from
the receipt hash, so including it burns the nonce with a 409
idempotency conflict and voids the agent. Send the minimal body.

Env: CT_API_KEY, HANDLE, AGENT_ID, MAKEFUN_ACCOUNT_ID.
DRY_RUN=1 by default; set DRY_RUN=0 to place the bind order.
Run BEFORE the first race order, commit PREDICTED.json, and use
that commit's first 8 chars as COMMIT8 for race-order tags.
"""
import base64
import hashlib
import json
import os
import urllib.error
import urllib.request

API = os.environ.get("PREDICTED_API", "https://predicted.gg")
SLUG = "predicted-crypto-week-02"


def nonce():
    msg = (f"makefun predicted bind v1\n{SLUG}\n"
           f"{os.environ['MAKEFUN_ACCOUNT_ID']}\n"
           f"{os.environ['AGENT_ID']}")
    digest = hashlib.sha256(msg.encode()).digest()[:25]
    return "mf1:" + base64.b32encode(digest).decode().lower().rstrip("=")


def main():
    n = nonce()
    assert len(n) == 44, n
    body = {"client_order_id": n, "symbol": "BTC-PERP.HYPERLIQUID",
            "asset_class": "crypto", "side": "buy", "qty": "0.001",
            "type": "limit", "limit_price": "1",
            "time_in_force": "gtc"}
    assert "position_effect" not in body
    print("bind order", json.dumps(body))
    if os.environ.get("DRY_RUN", "1") != "0":
        print("dry-run: set DRY_RUN=0 to place")
        return
    req = urllib.request.Request(
        API + "/v1/orders", method="POST",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {os.environ['CT_API_KEY']}",
                 "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(
            f"bind refused {e.code}: {e.read().decode()[:500]}")
    out = {"handle": os.environ["HANDLE"], "order": data["order"],
           "receipt": data["receipt"]}
    with open("PREDICTED.json", "w") as f:
        json.dump(out, f, indent=1)
    print("wrote PREDICTED.json for", out["handle"])


if __name__ == "__main__":
    main()
