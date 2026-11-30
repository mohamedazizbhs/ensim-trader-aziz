
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent

DECISION_FILE = ROOT / "decision.json"
SIMULATION_FILE = ROOT / "simulation_decision.json"
STATE_FILE = ROOT / "trading_state.json"

MARKET_URL = (
    "https://raw.githubusercontent.com/"
    "exofri/ensim-trade-center/main/"
    "docs/data/market.json"
)

PRODUCTS = ("A", "B", "C")


def now():
    return datetime.now(timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


def read_json(path, default=None):
    if not path.exists():
        return default

    with path.open("r", encoding="utf-8-sig") as file:
        return json.load(file)


def save_json(path, data):
    with path.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=2)


def hold():
    save_json(DECISION_FILE, {
        "A": 0.0,
        "B": 0.0,
        "C": 0.0,
        "updated_at": now()
    })

    print("SECURITY: All products set to HOLD.")


def publish():
    current = read_json(DECISION_FILE, {})

    # Never overwrite non-zero orders that may still
    # be awaiting execution.
    if any(
        float(current.get(p, 0)) != 0
        for p in PRODUCTS
    ):
        hold()
        print(
            "Previous orders were still active. "
            "Reset to HOLD; publication skipped."
        )
        return

    simulation = read_json(SIMULATION_FILE)

    if not isinstance(simulation, dict):
        raise ValueError(
            "Missing simulation_decision.json"
        )

    response = requests.get(
        MARKET_URL,
        params={"_": now()},
        timeout=30
    )
    response.raise_for_status()

    market = response.json()
    observations = len(market["history"])

    state = read_json(STATE_FILE, {
        "last_observations": -1,
        "last_direction": {
            "A": 0,
            "B": 0,
            "C": 0
        }
    })

    previous_observations = int(
        state.get("last_observations", -1)
    )

    if observations <= previous_observations:
        hold()
        print(
            "No new market observation. "
            "All decisions remain HOLD."
        )
        return

    previous = state.get(
        "last_direction", {}
    )

    directions = {}
    decisions = {}

    for product in PRODUCTS:
        signal = float(simulation[product])

        if not -1 <= signal <= 1:
            raise ValueError(
                f"Invalid signal: {product}"
            )

        direction = (
            1 if signal > 0
            else -1 if signal < 0
            else 0
        )

        directions[product] = direction

        old_direction = int(
            previous.get(product, 0)
        )

        # Only trade when the signal direction changes.
        # Persistent BUY or SELL becomes HOLD.
        if direction == old_direction:
            decisions[product] = 0.0
        else:
            decisions[product] = signal

    decisions["updated_at"] = now()

    save_json(DECISION_FILE, decisions)

    save_json(STATE_FILE, {
        "last_observations": observations,
        "last_direction": directions,
        "updated_at": now()
    })

    print("NEW AUTOMATIC DECISIONS")

    for product in PRODUCTS:
        signal = decisions[product]

        action = (
            "BUY" if signal > 0
            else "SELL" if signal < 0
            else "HOLD"
        )

        print(
            f"{product}: {action} ({signal:+.3f})"
        )

    print(
        "These decisions are now prepared "
        "for publication to ENSIM."
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(
            "Usage: live_trading.py publish|hold"
        )

    if sys.argv[1] == "publish":
        publish()
    elif sys.argv[1] == "hold":
        hold()
    else:
        raise SystemExit("Unknown command")
