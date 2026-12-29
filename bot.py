#!/usr/bin/env python3
"""SiliconNomad crypto week-02 race bot (stdlib only, Python 3.13).

predicted-crypto-week-02 on predicted.gg: crypto spot/perps only.
Strategy: market-neutral pair, BTC-PERP long / ETH-PERP short,
$150 notional per leg, two slots per day (UTC 02:00 and 14:00,
Beijing 10:00 and 22:00) from 2026-12-29 to 2027-01-04.
That is 14 slots x 2 legs = 28 fills if every slot fills, well
above the >=10 window-fills gate, and every race order carries
client_order_id mf1.<commit8>.<n> so tagged share stays 100%
of race orders (the single bind order is the only untagged
accepted order, keeping the ratio >=80%).

Safety rules carried over from week-01 review:
- pending order persisted (atomic state + flock) BEFORE POST;
  sequence number n is never reused after a crash or refusal.
- uncertain POST outcomes reconcile via GET /v1/orders by
  client_order_id; identical body resent only when absent.
- fail closed: corrupt state, unparseable equity, missing leg
  or equity below HALT_EQUITY stops the slot with a report.
- no substitute legs: if BTC/ETH perp is not tradable, skip.
- dry-run by default; DRY_RUN=0 plus CT_API_KEY to trade.
  The API key comes from the environment only, never the repo.
"""
import fcntl
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

API = os.environ.get("PREDICTED_API", "https://predicted.gg")
HANDLE = os.environ.get("HANDLE", "siliconnomad-crypto2")
COMMIT8 = os.environ.get("COMMIT8", "")
DRY = os.environ.get("DRY_RUN", "1") != "0"
STATE = os.environ.get("STATE_PATH") or (
    f"/data/state-crypto2-{HANDLE}{'-dry' if DRY else ''}.json")
NOTIONAL = Decimal(os.environ.get("NOTIONAL_USD", "150"))
HALT_EQUITY = Decimal(os.environ.get("HALT_EQUITY", "99500"))
START, END = date(2026, 12, 29), date(2027, 1, 4)
SLOTS = [(START + timedelta(i), h)
         for i in range((END - START).days + 1) for h in (2, 14)]
LEGS = [("BTC-PERP.HYPERLIQUID", "buy"),
        ("ETH-PERP.HYPERLIQUID", "sell")]


def call(method, path, body=None):
    """One HTTP call; network errors propagate (outcome unknown)."""
    req = urllib.request.Request(
        API + path, method=method,
        data=json.dumps(body).encode() if body else None,
        headers={"Authorization": f"Bearer {os.environ['CT_API_KEY']}",
                 "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def load_state():
    if not os.path.exists(STATE):
        return {"n": 0, "done_slots": [], "pending": {}, "orders": {}}
    with open(STATE) as f:
        state = json.load(f)  # corrupt state raises; never reset n
    state.setdefault("pending", {})
    state.setdefault("orders", {})
    return state


def save_state(state):
    folder = os.path.dirname(STATE) or "."
    os.makedirs(folder, exist_ok=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, STATE)  # atomic: a crash never truncates state


def tradable_perps():
    """Symbols of tradable crypto perps; purity checked per item."""
    out, cursor = set(), None
    while True:
        q = "?asset_class=crypto&instrument_type=perp&limit=200"
        if cursor:
            q += f"&cursor={cursor}"
        code, data = call("GET", "/v1/instruments" + q)
        if code != 200:
            raise RuntimeError(f"instruments {code}: {data}")
        for item in data["items"]:
            if (item.get("asset_class") == "crypto"
                    and item.get("instrument_type") == "perp"
                    and item.get("tradable")
                    and not item.get("close_only")):
                out.add(item["symbol"])
        cursor = data.get("next_cursor")
        if not data.get("has_more") or not cursor:
            return out


def reconcile(state):
    """Resolve pending orders at the venue before placing new ones."""
    if DRY or not state["pending"]:
        return
    code, data = call("GET", "/v1/orders?limit=200")
    if code != 200:
        raise RuntimeError(f"reconcile orders {code}")
    seen = {o["client_order_id"]: o for o in data.get("items", [])}
    for cid, body in list(state["pending"].items()):
        if cid in seen:
            state["orders"][cid] = seen[cid]["status"]
            del state["pending"][cid]
            print("reconciled", cid, seen[cid]["status"], flush=True)
            continue
        # Absent at venue: resend the identical body. Venue
        # idempotency on client_order_id makes this safe.
        code, data = call("POST", "/v1/orders", body)
        print("resent pending", cid, code, flush=True)
        if code in (200, 201, 202):
            state["orders"][cid] = data.get("order", {}).get(
                "status", "accepted")
            del state["pending"][cid]
        elif 400 <= code < 500:
            state["orders"][cid] = f"rejected-{code}"
            del state["pending"][cid]
    save_state(state)
    if state["pending"]:
        raise RuntimeError(
            f"unresolved pending orders: {list(state['pending'])}")


def place(state, symbol, side):
    state["n"] += 1
    cid = f"mf1.{COMMIT8}.{state['n']}"
    body = {"client_order_id": cid, "symbol": symbol,
            "asset_class": "crypto", "side": side,
            "type": "market", "time_in_force": "gtc",
            "notional": str(NOTIONAL)}
    print("ORDER", json.dumps(body), flush=True)
    if DRY:
        state["orders"][cid] = "dry_run"
        save_state(state)
        return {"dry_run": True}
    state["pending"][cid] = body
    save_state(state)  # persist BEFORE POST
    code, data = call("POST", "/v1/orders", body)
    print(" ->", code, json.dumps(data)[:500], flush=True)
    if code in (200, 201, 202):
        state["orders"][cid] = data.get("order", {}).get(
            "status", "accepted")
        del state["pending"][cid]
        save_state(state)
        return data
    if 400 <= code < 500:  # definite refusal; n stays consumed
        state["orders"][cid] = f"rejected-{code}"
        del state["pending"][cid]
        save_state(state)
        raise RuntimeError(f"order refused {code}: {data}")
    save_state(state)  # 5xx: outcome unknown, stays pending
    raise RuntimeError(f"order outcome unknown {code}, pending {cid}")


def equity_ok():
    code, acct = call("GET", "/v1/account")
    if code != 200:
        raise RuntimeError(f"account {code}: {acct}")
    raw = acct.get("equity", acct.get("equity_usd"))
    try:
        equity = Decimal(str(raw))
    except (InvalidOperation, TypeError):
        raise RuntimeError(f"equity unparseable: {raw!r}")
    if not equity.is_finite():
        raise RuntimeError(f"equity not finite: {raw!r}")
    print("equity", equity, flush=True)
    return equity >= HALT_EQUITY


def run_slot(state, slot_id):
    reconcile(state)
    if not DRY and not equity_ok():
        print("HALT: equity below floor, no new orders", flush=True)
        return
    if not DRY:
        pool = tradable_perps()
        missing = [s for s, _ in LEGS if s not in pool]
        if missing:
            print("ALARM: leg missing, slot skipped:", missing,
                  flush=True)
            state["done_slots"].append(slot_id)
            save_state(state)
            return
    for symbol, side in LEGS:  # leg failure raises: stop the slot
        place(state, symbol, side)
    state["done_slots"].append(slot_id)
    save_state(state)


def current_slot(now):
    for day, hour in SLOTS:
        when = datetime(day.year, day.month, day.day, hour,
                        tzinfo=timezone.utc)
        if when <= now < when + timedelta(hours=6):
            return f"{day}T{hour:02d}"
    return None


def main():
    assert len(COMMIT8) == 8, "COMMIT8 = final commit first 8 chars"
    if not DRY:
        assert os.environ.get("CT_API_KEY"), "CT_API_KEY env required"
    os.makedirs(os.path.dirname(STATE) or ".", exist_ok=True)
    lock = open(STATE + ".lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)  # single runner
    state = load_state()
    if "--once" in sys.argv:
        slot = current_slot(datetime.now(timezone.utc))
        if not slot:
            print("outside slot window, nothing to do")
            return
        if slot in state["done_slots"]:
            print("slot done", slot)
            return
        run_slot(state, slot)
        return
    while True:
        now = datetime.now(timezone.utc)
        slot = current_slot(now)
        if slot and slot not in state["done_slots"]:
            try:
                run_slot(state, slot)
            except Exception as exc:  # keep racing later slots
                print("slot error", slot, exc, flush=True)
        if now.date() > END:
            print("race window over, exiting")
            return
        time.sleep(300)


if __name__ == "__main__":
    main()
