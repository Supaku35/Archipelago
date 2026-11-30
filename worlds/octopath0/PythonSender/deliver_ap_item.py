import argparse
import asyncio
import os
import uuid
from pathlib import Path

from save_binding import request_save_binding
from ap_connection import SEED, expect
from ap_history import EXPECTED_ITEM, read_verified_history, plan_pending
from two_chest_profiles import REVISED_SEED, REVISED_SLOT_DATA
from bridge_io import BridgeCancelled, publish, wait_for_bridge_response

def main(argv=None, *, run_state=None, room=None):
    if run_state is None:
        run_state = {"delivery_attempted": False, "processed": False}
    parser = argparse.ArgumentParser()
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--replay-index-zero", action="store_true")
    parser.add_argument("--profile", choices=("prototype", "revised"), default="prototype")
    args = parser.parse_args(argv)
    revised = args.profile == "revised"
    seed = REVISED_SEED if revised else SEED
    item_id = REVISED_SLOT_DATA["items"][0]["ap_item_id"] if revised else EXPECTED_ITEM["item"]
    if args.timeout < 1:
        raise RuntimeError("Timeout must be positive.")

    options = {"room": room} if room is not None else {"revised": revised}
    history = asyncio.run(read_verified_history(**options))
    items_by_ap = None
    if room is not None:
        seed = room.seed
        items_by_ap = {row["ap_item_id"]: row for row in room.slot_data["items"]}
        item_id = room.slot_data["items"][0]["ap_item_id"]
    binding = request_save_binding("authorize", **options)
    if binding is None:
        raise RuntimeError("No live binding. Initialize it separately first.")

    expect("Live seed", binding["seed"], seed)
    expect("Live team", binding["team"], 0)
    expected_slot = getattr(room, "slot", 1) if room is not None else 1
    expect("Live slot", binding["slot"], expected_slot)
    if items_by_ap is not None:
        pending = plan_pending(history, binding["next_index"], item_ids=set(items_by_ap))
    else:
        pending = plan_pending(history, binding["next_index"], item_id=item_id)

    if args.replay_index_zero:
        if binding["next_index"] < 1:
            raise RuntimeError("Duplicate test requires live progress of at least 1.")
        pending = [(0, history[0])]
        print("DUPLICATE TEST: replaying index 0; no grant should occur.")
    elif not pending:
        print("Already caught up. No delivery request published.")
        print("Press Ctrl+F3 to clear this run's authorization.")
        return
    elif revised or room is not None:
        # Observe the inventory delta for one received index per authorization.
        pending = pending[:1]

    root = os.environ.get("LOCALAPPDATA")
    if not root:
        raise RuntimeError("LOCALAPPDATA is unavailable.")
    folder = Path(root) / "OctopathArchipelagoBridge"

    for index, item in pending:
        request_id = uuid.uuid4().hex
        header = "OT0AP_LIVE_V1"
        bridge_item = item["item"]
        if room is not None:
            header = "OT0AP_BOUND_ITEM_V1"
            spec = items_by_ap[item["item"]]
            bridge_item = spec["game_item_id"]
            print(f"Delivering {spec['name']} (AP {item['item']} -> game {bridge_item}, qty {spec['quantity']}).", flush=True)
        payload = (
            f"{header}\n{request_id}\n{binding['token']}\n"
            f"{seed}\n0\n{expected_slot}\n{index}\n{bridge_item}\nEND\n"
        )
        # An earlier processed response does not confirm this new request.
        run_state["processed"] = False
        run_state["delivery_attempted"] = True
        publish(folder / "inbox.txt", payload)
        print(f"Published live index {index}; request {request_id}", flush=True)
        print("Import and guarded application are automatic. Ctrl+F3 disarms and cancels a staged request.", flush=True)
        next_index, _ = wait_for_bridge_response(
            folder, request_id, "processed", args.timeout,
            expected_save=binding["save_name"],
        )
        expected = binding["next_index"] if args.replay_index_zero else index + 1
        expect("Processed live progress", next_index, expected)
        run_state["processed"] = True
        run_state["confirmed_next_index"] = next_index
        print(f"Live index {index} accounted for in memory; next index={next_index}.")

    print("Save normally to persist the confirmed inventory and delivery index.")
    print("Press Ctrl+F3 to clear this run's authorization. No checks or goal submitted.")


def run_cli(argv=None, *, room=None):
    state = {"delivery_attempted": False, "processed": False}
    try:
        main(argv, run_state=state, room=room)
    except BridgeCancelled:
        print("Live delivery cancelled: the bridge discarded this staged request.")
        print("No grant or progress change for the cancelled request. No automatic retry.")
        if "confirmed_next_index" in state:
            print(f"Earlier deliveries were confirmed through next index {state['confirmed_next_index']} in memory.")
        return 1
    except KeyboardInterrupt:
        print("Stopped by user.")
        print_delivery_stop_guidance(state)
        return 0
    except Exception as exc:
        print(f"Live delivery stopped: {type(exc).__name__}: {exc}")
        print_delivery_stop_guidance(state)
        return 1
    return 0


def print_delivery_stop_guidance(state):
    if state["processed"]:
        print(f"A processed response was verified: live progress is {state.get('confirmed_next_index', 'unknown')} in memory.")
        print("Press Ctrl+F3 to clear this run's authorization.")
        print("Inspect the result before retrying; normal saving persists it.")
    elif state["delivery_attempted"]:
        print(
            "Delivery outcome is not confirmed. Press Ctrl+F3 in-game; "
            "a request may still be pending or may already have been applied."
        )
        print("Inspect before retrying. No automatic retry.")
    else:
        print("This run did not attempt to publish a live delivery request.")
        print("Press Ctrl+F3 to clear any remaining bridge authorization.")


if __name__ == "__main__":
    raise SystemExit(run_cli())


