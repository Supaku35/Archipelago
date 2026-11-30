"""Continuous automatic Archipelago client for Octopath Traveler 0.

Connects to an AP server, scouts all enabled chest locations so you see exact item
names and recipients, continuously submits opened chests, and auto-delivers incoming
items to the matching bound save with zero hotkeys during play.

Uses per-slot bridge files (auto_*_<slot>.txt) so multiple player clients (e.g. P1
and P2) can stay open simultaneously and survive save reloads or slot switches.
"""
import argparse
import asyncio
import json
import os
from pathlib import Path
import time
import uuid

from websockets import connect

from ap_connection import GAME, SERVER, expect
from generated_room import GeneratedRoom


def atomic_write(path: Path, text: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def parse_auto_state(raw: str, session_id: str):
    lines = raw.replace("\r\n", "\n").strip("\n").split("\n")
    if len(lines) != 7 or lines[0] != "OT0AP_AUTO_STATE_V1" or lines[6] != "END":
        return None
    if lines[1] != session_id:
        return None
    status = lines[2]
    try:
        next_index = int(lines[3])
    except ValueError:
        return None
    save_name = lines[4]
    detail = lines[5]
    chest_states = {}
    if status == "ready" and detail:
        for part in detail.split(","):
            if "=" not in part:
                continue
            k, v = part.split("=", 1)
            try:
                chest_states[int(k)] = v
            except ValueError:
                pass
    return {
        "status": status,
        "next_index": next_index,
        "save_name": save_name,
        "detail": detail,
        "chests": chest_states,
    }


def parse_deliver_ack(raw: str, request_id: str):
    lines = raw.replace("\r\n", "\n").strip("\n").split("\n")
    if len(lines) != 6 or lines[0] != "OT0AP_AUTO_DELIVER_ACK_V1" or lines[5] != "END":
        return None
    if lines[1] != request_id:
        return None
    try:
        next_index = int(lines[3])
    except ValueError:
        next_index = -1
    return {
        "status": lines[2],
        "next_index": next_index,
        "detail": lines[4],
    }


def format_auto_config(session_id: str, seed: str, team: int, slot: int, treasure_ids) -> str:
    ids_csv = ",".join(str(i) for i in sorted(treasure_ids))
    return "\n".join([
        "OT0AP_AUTO_V1",
        session_id,
        seed,
        str(team),
        str(slot),
        ids_csv,
        "END",
    ]) + "\n"


def format_auto_deliver(request_id: str, seed: str, team: int, slot: int, start_index: int, game_item_id: int) -> str:
    return "\n".join([
        "OT0AP_AUTO_DELIVER_V1",
        request_id,
        seed,
        str(team),
        str(slot),
        str(start_index),
        str(game_item_id),
        "END",
    ]) + "\n"


class LiveClient:
    def __init__(self, seed: str, player: str, server: str, bridge_dir: Path):
        self.room = GeneratedRoom(seed, player)
        self.seed = seed
        self.player = player
        self.server = server
        self.bridge_dir = bridge_dir
        self.session_id = uuid.uuid4().hex

        self.team = 0
        self.slot = None
        self.slot_names = {}
        self.slot_games = {}
        self.item_id_to_name = {}       # (game, item_id) -> name
        self.location_id_to_name = {}   # (game, loc_id) -> name
        self.treasure_to_loc = {}       # game_treasure_id -> {"ap_location_id", "name"}
        self.ap_item_to_spec = {}       # ap_item_id -> {"game_item_id", "name", "quantity"}

        self.checked_locations = set()
        self.submitted_locations = set()
        self.scouted = {}               # ap_location_id -> (item_name, recipient_name)
        self.received_by_index = {}     # exact server index -> NetworkItem dict
        self.needs_sync = False

        self.last_bridge_banner = None
        self.last_save_name = None
        self.last_chest_states = {}
        self.in_flight_delivery = None  # {"request_id", "index", "spec", "sender", "sent_at"}

    def slot_path(self, prefix: str) -> Path:
        return self.bridge_dir / f"{prefix}_{self.slot}.txt"

    def player_name(self, slot_id: int) -> str:
        if slot_id == 0:
            return "Archipelago"
        return self.slot_names.get(slot_id, f"Slot {slot_id}")

    def resolve_item_name(self, item_id: int, target_slot: int) -> str:
        game = self.slot_games.get(target_slot, GAME)
        name = self.item_id_to_name.get((game, item_id))
        if name:
            return name
        for (_, iid), iname in self.item_id_to_name.items():
            if iid == item_id:
                return iname
        return f"Item #{item_id}"

    def ingest_data_package(self, data: dict) -> None:
        games = data.get("games", {})
        for game_name, gdata in games.items():
            for name, iid in gdata.get("item_name_to_id", {}).items():
                self.item_id_to_name[(game_name, iid)] = name
            for name, lid in gdata.get("location_name_to_id", {}).items():
                self.location_id_to_name[(game_name, lid)] = name

    def ingest_received_items(self, packet: dict) -> None:
        index = packet.get("index", 0)
        items = packet.get("items", [])
        if index == 0:
            self.received_by_index = {}
            self.needs_sync = False
        elif index > 0 and any(i not in self.received_by_index for i in range(index)):
            self.needs_sync = True
        for offset, item in enumerate(items):
            abs_idx = index + offset
            self.received_by_index[abs_idx] = item
            spec = self.ap_item_to_spec.get(item.get("item"))
            iname = spec["name"] if spec else self.resolve_item_name(item.get("item"), self.slot or 1)
            sender = self.player_name(item.get("player", 0))
            if index > 0:
                print(f"[AP] Received {iname} from {sender} (index #{abs_idx})", flush=True)

    def ingest_location_info(self, packet: dict) -> None:
        for entry in packet.get("locations", []):
            lid = entry.get("location")
            iid = entry.get("item")
            recipient = entry.get("player")
            if lid is not None and iid is not None and recipient is not None:
                self.scouted[lid] = (
                    self.resolve_item_name(iid, recipient),
                    self.player_name(recipient),
                )

    def cleanup_bridge_files(self) -> None:
        if self.slot is None:
            return
        for prefix in ("auto_config", "auto_deliver"):
            try:
                self.slot_path(prefix).unlink(missing_ok=True)
            except OSError:
                pass

    def _clear_in_flight(self, deliver_path: Path) -> None:
        if self.in_flight_delivery is not None:
            self.in_flight_delivery = None
            try:
                deliver_path.unlink(missing_ok=True)
            except OSError:
                pass

    async def run(self) -> None:
        self.bridge_dir.mkdir(parents=True, exist_ok=True)
        print(f"Connecting to {self.server} as {self.player} (seed {self.seed})...", flush=True)
        try:
            async with connect(self.server, open_timeout=10, close_timeout=5, max_size=2_097_152) as ws:
                room_info = await self._recv_until(ws, "RoomInfo")
                expect("Seed", room_info.get("seed_name"), self.seed)
                games_in_room = room_info.get("games", [])
                if GAME not in games_in_room:
                    raise RuntimeError(f"{GAME} is not in this room.")

                await ws.send(json.dumps([{"cmd": "GetDataPackage", "games": games_in_room}]))
                dp = await self._recv_until(ws, "DataPackage")
                self.ingest_data_package(dp.get("data", {}))
                ot0_pkg = dp.get("data", {}).get("games", {}).get(GAME, {})

                await ws.send(json.dumps([{
                    "cmd": "Connect",
                    "password": None,
                    "game": GAME,
                    "name": self.player,
                    "uuid": uuid.uuid4().hex,
                    "version": {"major": 0, "minor": 6, "build": 9, "class": "Version"},
                    "items_handling": 0b111,
                    "tags": ["AP"],
                    "slot_data": True,
                }]))
                connected = await self._recv_until(ws, "Connected")
                self.team = connected.get("team", 0)
                self.slot = connected.get("slot", 1)
                slot_info = connected.get("slot_info", {})
                for sid_str, info in slot_info.items():
                    sid = int(sid_str)
                    self.slot_names[sid] = info.get("name", f"Slot {sid}")
                    self.slot_games[sid] = info.get("game", GAME)

                slot_data = connected.get("slot_data")
                self.room.validate_slot(slot_data, ot0_pkg, slot=self.slot, slot_info=slot_info)
                self.room.slot_data = slot_data
                self.checked_locations = set(connected.get("checked_locations", []))

                for row in slot_data["locations"]:
                    self.treasure_to_loc[row["game_treasure_id"]] = row
                for row in slot_data["items"]:
                    self.ap_item_to_spec[row["ap_item_id"]] = row

                all_ap_locs = [row["ap_location_id"] for row in slot_data["locations"]]
                await ws.send(json.dumps([{"cmd": "LocationScouts", "locations": all_ap_locs, "create_as_hint": 0}]))

                cfg_text = format_auto_config(
                    self.session_id, self.seed, self.team, self.slot, self.treasure_to_loc.keys()
                )
                atomic_write(self.slot_path("auto_config"), cfg_text)

                print(f"Connected! Team {self.team}, Slot {self.slot} ({self.player}).", flush=True)
                print(f"Watching {len(self.treasure_to_loc)} chests automatically; press Ctrl+C to stop.", flush=True)
                print(f"Already checked on server: {len(self.checked_locations)}/{len(self.treasure_to_loc)}", flush=True)
                print(f"Server received-item history: {len(self.received_by_index)} item(s).", flush=True)
                for idx in sorted(self.received_by_index):
                    item = self.received_by_index[idx]
                    spec = self.ap_item_to_spec.get(item.get("item"))
                    iname = spec["name"] if spec else self.resolve_item_name(item.get("item"), self.slot)
                    sender = self.player_name(item.get("player", 0))
                    print(f"  #{idx}: {iname} (from {sender})", flush=True)

                listener = asyncio.create_task(self._ws_loop(ws))
                poller = asyncio.create_task(self._bridge_loop(ws))
                done, pending = await asyncio.wait(
                    {listener, poller}, return_when=asyncio.FIRST_EXCEPTION
                )
                for task in pending:
                    task.cancel()
                for task in done:
                    exc = task.exception()
                    if exc:
                        raise exc
        finally:
            self.cleanup_bridge_files()

    async def _recv_until(self, ws, wanted: str):
        while True:
            packets = json.loads(await ws.recv())
            matched = None
            for pkt in packets:
                cmd = pkt.get("cmd")
                if cmd in {"ConnectionRefused", "InvalidPacket"}:
                    raise RuntimeError(f"Server rejected connection: {pkt!r}")
                if cmd == "ReceivedItems":
                    self.ingest_received_items(pkt)
                elif cmd == "LocationInfo":
                    self.ingest_location_info(pkt)
                if cmd == wanted and matched is None:
                    matched = pkt
            if matched is not None:
                return matched

    async def _ws_loop(self, ws) -> None:
        async for raw in ws:
            packets = json.loads(raw)
            for pkt in packets:
                cmd = pkt.get("cmd")
                if cmd == "ReceivedItems":
                    self.ingest_received_items(pkt)
                elif cmd == "LocationInfo":
                    self.ingest_location_info(pkt)
                elif cmd == "RoomUpdate":
                    if "checked_locations" in pkt:
                        self.checked_locations.update(pkt["checked_locations"])

    async def _bridge_loop(self, ws) -> None:
        state_path = self.slot_path("auto_state")
        ack_path = self.slot_path("auto_deliver_ack")
        deliver_path = self.slot_path("auto_deliver")

        while True:
            await asyncio.sleep(0.35)
            if not state_path.exists():
                continue
            try:
                raw_state = state_path.read_text(encoding="utf-8")
            except OSError:
                continue
            state = parse_auto_state(raw_state, self.session_id)
            if not state:
                continue

            status = state["status"]
            if status != "ready":
                self._clear_in_flight(deliver_path)
                self.last_save_name = None
                banner = (status, state["detail"])
                if banner != self.last_bridge_banner:
                    self.last_bridge_banner = banner
                    if status == "paused":
                        print(f"[GAME] Paused ({state['detail']}). Waiting for {self.player} (Slot {self.slot}) save...", flush=True)
                    elif status == "mismatch":
                        print(f"[GAME] Loaded save has a different seed ({state['detail']}); paused.", flush=True)
                    else:
                        print(f"[GAME] Bridge status={status}: {state['detail']}", flush=True)
                continue

            # Detect fresh save load / reload
            if state["save_name"] != self.last_save_name:
                self._clear_in_flight(deliver_path)
                self.last_save_name = state["save_name"]
                self.last_bridge_banner = ("ready", self.slot, state["save_name"])
                print(
                    f"[GAME] Live save linked for {self.player} "
                    f"(Slot {self.slot}, delivered index={state['next_index']}).",
                    flush=True,
                )

            # 1. Check for newly opened chests and auto-submit to AP
            to_submit = []
            for tid, chest_state in sorted(state["chests"].items()):
                if self.last_chest_states.get(tid) != chest_state:
                    self.last_chest_states[tid] = chest_state
                if chest_state == "checked":
                    row = self.treasure_to_loc.get(tid)
                    if not row:
                        continue
                    ap_loc = row["ap_location_id"]
                    if ap_loc not in self.checked_locations and ap_loc not in self.submitted_locations:
                        to_submit.append(row)

            if to_submit:
                loc_ids = [r["ap_location_id"] for r in to_submit]
                await ws.send(json.dumps([{"cmd": "LocationChecks", "locations": loc_ids}]))
                for r in to_submit:
                    lid = r["ap_location_id"]
                    self.submitted_locations.add(lid)
                    if lid in self.scouted:
                        iname, recipient = self.scouted[lid]
                        print(f"[CHECK] {r['name']} -> Sent {iname} to {recipient}", flush=True)
                    else:
                        print(f"[CHECK] {r['name']} (AP {lid}) -> Submitted!", flush=True)

            # 2. Handle in-flight delivery ack (with 5s timeout recovery)
            if self.in_flight_delivery is not None:
                if ack_path.exists():
                    try:
                        raw_ack = ack_path.read_text(encoding="utf-8")
                    except OSError:
                        raw_ack = ""
                    ack = parse_deliver_ack(raw_ack, self.in_flight_delivery["request_id"])
                    if ack is not None:
                        req = self.in_flight_delivery
                        self._clear_in_flight(deliver_path)
                        if ack["status"] in ("processed", "duplicate"):
                            tag = "DELIVERED" if ack["status"] == "processed" else "ALREADY DELIVERED"
                            print(
                                f"[{tag}] {req['spec']['name']} (from {req['sender']}) "
                                f"-> index {req['index']} -> {ack['next_index']}",
                                flush=True,
                            )
                        else:
                            print(f"[ERROR] Delivery failed at index {req['index']}: {ack['detail']}", flush=True)
                        continue
                if time.monotonic() - self.in_flight_delivery["sent_at"] > 5.0:
                    print(f"[WARN] Delivery ack timed out for index {self.in_flight_delivery['index']}; retrying.", flush=True)
                    self._clear_in_flight(deliver_path)
                continue

            # 3. Request Sync if a gap was ever detected, then queue next exact index
            if self.needs_sync:
                self.needs_sync = False
                await ws.send(json.dumps([{"cmd": "Sync"}]))
                continue

            save_next = state["next_index"]
            if save_next >= 0 and save_next in self.received_by_index:
                net_item = self.received_by_index[save_next]
                ap_item_id = net_item.get("item")
                spec = self.ap_item_to_spec.get(ap_item_id)
                if not spec:
                    print(f"[WARN] Unsupported AP item {ap_item_id} at index {save_next}; skipping.", flush=True)
                    continue
                req_id = uuid.uuid4().hex
                payload = format_auto_deliver(
                    req_id, self.seed, self.team, self.slot, save_next, spec["game_item_id"]
                )
                atomic_write(deliver_path, payload)
                self.in_flight_delivery = {
                    "request_id": req_id,
                    "index": save_next,
                    "spec": spec,
                    "sender": self.player_name(net_item.get("player", 0)),
                    "sent_at": time.monotonic(),
                }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", required=True, help="Server seed name, including leading zeroes.")
    parser.add_argument("--player", required=True, help="AP player/slot name (e.g., OT0FlatlandsP1).")
    parser.add_argument("--server", default=SERVER, help=f"AP WebSocket server URL (default: {SERVER}).")
    args = parser.parse_args(argv)

    root = os.environ.get("LOCALAPPDATA")
    if not root:
        raise RuntimeError("LOCALAPPDATA is unavailable.")
    bridge_dir = Path(root) / "OctopathArchipelagoBridge"
    client = LiveClient(args.seed, args.player, args.server, bridge_dir)
    try:
        asyncio.run(client.run())
    except KeyboardInterrupt:
        print("\nLive client stopped cleanly.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
