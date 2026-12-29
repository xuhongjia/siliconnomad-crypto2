#!/usr/bin/env python3
"""Entrypoint for the make.fun grader sandbox (no network, no secrets).

Copies PREDICTED.json to /output/PREDICTED.json when present and
prints the strategy summary. Live trading runs outside the sandbox
via bot.py --once on the operator's schedule; bind.py produced the
PREDICTED.json bind-by-receipt file before the first race order.
"""
import json
import os
import shutil


def main():
    print("SiliconNomad Crypto2: BTC-PERP long / ETH-PERP short, "
          "$150 per leg, slots UTC 02:00 and 14:00, "
          "2026-12-29..2027-01-04, mf1.<commit8>.<n> tags.")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    if os.path.exists("PREDICTED.json"):
        with open("PREDICTED.json", encoding="utf-8") as fh:
            json.load(fh)  # fail loudly on a malformed bind file
        os.makedirs(out_dir, exist_ok=True)
        shutil.copyfile("PREDICTED.json", os.path.join(out_dir, "PREDICTED.json"))
        print(f"copied PREDICTED.json to {out_dir}/PREDICTED.json")
    else:
        print("PREDICTED.json not present yet (bind not run)")


if __name__ == "__main__":
    main()
