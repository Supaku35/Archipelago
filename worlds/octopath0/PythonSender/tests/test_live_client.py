import asyncio
import json
import sys
import unittest
from pathlib import Path

SENDER = Path(__file__).resolve().parents[1]
if str(SENDER) not in sys.path:
    sys.path.insert(0, str(SENDER))

from live_client import (
    LiveClient,
    format_auto_config,
    format_auto_deliver,
    parse_auto_state,
    parse_deliver_ack,
)


class LiveClientTests(unittest.TestCase):
    def test_parse_auto_state_ready(self):
        sid = "a" * 32
        raw = f"OT0AP_AUTO_STATE_V1\n{sid}\nready\n3\nQPSaveData_1\n1090=checked,2072=unopened,70115=checked\nEND\n"
        parsed = parse_auto_state(raw, sid)
        self.assertEqual(parsed["status"], "ready")
        self.assertEqual(parsed["next_index"], 3)
        self.assertEqual(parsed["save_name"], "QPSaveData_1")
        self.assertEqual(parsed["chests"], {1090: "checked", 2072: "unopened", 70115: "checked"})

    def test_parse_auto_state_rejects_wrong_session(self):
        raw = f"OT0AP_AUTO_STATE_V1\n{'a'*32}\nready\n0\nQPSaveData_1\n70115=unopened\nEND\n"
        self.assertIsNone(parse_auto_state(raw, "b" * 32))

    def test_parse_deliver_ack(self):
        rid = "f" * 32
        raw = f"OT0AP_AUTO_DELIVER_ACK_V1\n{rid}\nprocessed\n4\nDelivered.\nEND\n"
        ack = parse_deliver_ack(raw, rid)
        self.assertEqual(ack["status"], "processed")
        self.assertEqual(ack["next_index"], 4)

    def test_format_config_and_deliver(self):
        sid = "1" * 32
        cfg = format_auto_config(sid, "12345", 0, 2, [70115, 2072, 1090])
        self.assertIn("1090,2072,70115", cfg)
        dlv = format_auto_deliver(sid, "12345", 0, 2, 0, 900001)
        self.assertTrue(dlv.startswith("OT0AP_AUTO_DELIVER_V1\n"))
        self.assertTrue(dlv.endswith("900001\nEND\n"))

    def test_per_slot_paths_are_isolated(self):
        c1 = LiveClient("12345", "OT0FlatlandsP1", "ws://127.0.0.1:38281", Path("/tmp/b"))
        c2 = LiveClient("12345", "OT0FlatlandsP2", "ws://127.0.0.1:38281", Path("/tmp/b"))
        c1.slot, c2.slot = 1, 2
        self.assertNotEqual(c1.slot_path("auto_config"), c2.slot_path("auto_config"))
        self.assertEqual(c2.slot_path("auto_state").name, "auto_state_2.txt")

    def test_ingest_received_items_and_scouts(self):
        c = LiveClient("12345", "OT0FlatlandsP1", "ws://127.0.0.1:38281", Path("."))
        c.slot = 1
        c.slot_names = {1: "OT0FlatlandsP1", 2: "OT0FlatlandsP2"}
        c.slot_games = {1: "Octopath Traveler 0", 2: "Octopath Traveler 0"}
        c.ingest_data_package({
            "games": {
                "Octopath Traveler 0": {
                    "item_name_to_id": {"Flatlands Region Access": 10900001, "Small Shield": 10110001},
                    "location_name_to_id": {"North Theatropolis Plains - Center Fenced Chest": 10002072},
                }
            }
        })
        c.ingest_location_info({
            "locations": [{"location": 10002072, "item": 10900001, "player": 2}]
        })
        self.assertEqual(c.scouted[10002072], ("Flatlands Region Access", "OT0FlatlandsP2"))
        c.ingest_received_items({"index": 0, "items": [{"item": 10110001, "player": 2}]})
        c.ingest_received_items({"index": 1, "items": [{"item": 10900001, "player": 2}]})
        self.assertEqual(len(c.received_by_index), 2)
        self.assertEqual(c.received_by_index[1]["item"], 10900001)

    def test_recv_until_keeps_same_frame_received_items(self):
        class FakeWS:
            async def recv(self):
                return json.dumps([
                    {"cmd": "Connected", "team": 0, "slot": 2},
                    {"cmd": "ReceivedItems", "index": 0, "items": [{"item": 10900001, "player": 1}]},
                ])

        c = LiveClient("12345", "OT0FlatlandsP2", "ws://127.0.0.1:38281", Path("."))
        connected = asyncio.run(c._recv_until(FakeWS(), "Connected"))
        self.assertEqual(connected["slot"], 2)
        self.assertEqual(len(c.received_by_index), 1)
        self.assertEqual(c.received_by_index[0]["item"], 10900001)


    def test_gap_index_never_shifts_into_zero(self):
        c = LiveClient("12345", "OT0FlatlandsP2", "ws://127.0.0.1:38281", Path("."))
        c.slot = 2
        c.ingest_received_items({"index": 1, "items": [{"item": 10110001, "player": 1}]})
        self.assertNotIn(0, c.received_by_index)
        self.assertEqual(c.received_by_index[1]["item"], 10110001)
        self.assertTrue(c.needs_sync)

if __name__ == "__main__":
    unittest.main()
