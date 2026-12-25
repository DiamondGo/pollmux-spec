#!/usr/bin/env python3
"""Check the test vectors against the rules stated in the specification.

This is an independent re-derivation from the prose of PROTOCOL.md and
YAMUX_PROFILE.md, written without reference to any implementation's code. It
catches vectors that contradict the specification text. It does not replace
running the vectors against an implementation.
"""

import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VECTORS = ROOT / "vectors"

failures = []


def check(cond, where, msg):
    if not cond:
        failures.append(f"{where}: {msg}")


def load(name):
    with open(VECTORS / name, encoding="utf-8") as f:
        return json.load(f)


# ---- PROTOCOL.md §10, §13.2 ----

def frame_payload(case):
    data = bytes.fromhex(case.get("data_hex", ""))
    t = case["type"]
    if t == 0x05:
        return struct.pack(">Q", case["offset"])
    if t == 0x06:
        return struct.pack(">Q", case["offset"]) + data
    return data


def encode_frame(case):
    payload = frame_payload(case)
    return bytes([case["type"]]) + struct.pack(">I", len(payload)) + payload


def decode_frames(body, max_payload):
    frames, pos = [], 0
    while True:
        if pos == len(body):
            return frames, "eof"
        if len(body) - pos < 5:
            return frames, "truncated"
        t = body[pos]
        (n,) = struct.unpack(">I", body[pos + 1:pos + 5])
        bound = {0x05: 8, 0x06: max_payload + 8}.get(t, max_payload)
        if n > bound:
            return frames, "too_large"
        if len(body) - pos - 5 < n:
            return frames, "truncated"
        payload = body[pos + 5:pos + 5 + n]
        pos += 5 + n
        frame = {"type": t, "data_hex": ""}
        if t in (0x05, 0x06):
            frame["offset"] = struct.unpack(">Q", payload[:8])[0]
            if t == 0x06:
                frame["data_hex"] = payload[8:].hex()
        else:
            frame["data_hex"] = payload.hex()
        frames.append(frame)
        if t in (0x03, 0x04):
            return frames, "eof" if pos == len(body) else "trailing"


def check_frames():
    f = load("frames.json")
    for c in f["encode"]:
        where = f"frames.json encode/{c['name']}"
        check(encode_frame(c).hex() == c["hex"], where, "encoding does not match")
        if c["type"] in (0x02, 0x03, 0x04):
            check(c["data_hex"] == "", where, "Heartbeat/End/Gone must have no payload")
    for c in f["decode"]:
        where = f"frames.json decode/{c['name']}"
        frames, end = decode_frames(bytes.fromhex(c["hex"]), c["max_payload"])
        want = [{k: v for k, v in fr.items() if k in ("type", "offset", "data_hex")} for fr in c["frames"]]
        check(frames == want, where, f"frames {frames} != {want}")
        check(end == c["end"], where, f"end {end} != {c['end']}")


def check_ws():
    f = load("ws_messages.json")
    for c in f["cases"]:
        where = f"ws_messages.json/{c['name']}"
        msg = bytes.fromhex(c["hex"])
        if not c["valid"]:
            check(len(msg) == 0 or msg[0] not in (0x01, 0x02, 0x05, 0x06), where, "invalid case looks valid")
            continue
        check(c["type"] in (0x01, 0x02, 0x05, 0x06), where, "type not used on WebSocket")
        check(msg == bytes([c["type"]]) + frame_payload(c), where, "encoding does not match")


# ---- PROTOCOL.md §5–§7 ----

DEFAULT_LIMITS = {
    "max_send_bytes": 1048576,
    "poll_timeout_ms": 30000,
    "session_timeout_ms": 60000,
    "poll_buffer_bytes": 262144,
}


def negotiate(server, req):
    s_stream = server["poll_mode"] == "stream"
    poll_mode = "stream" if s_stream and req.get("prefer_stream_mode") else "batch"
    upload = "stream" if s_stream and req.get("prefer_stream_upload") else ""
    transport = "websocket" if server["enable_websocket"] and req.get("prefer_websocket") else ""
    resumable = bool(
        server["enable_resume"] and req.get("prefer_resume") and (
            transport == "websocket" or req.get("batch_resume")
            or (poll_mode == "stream" and upload == "stream")))
    batch_resume = resumable and bool(req.get("batch_resume"))
    limits = dict(DEFAULT_LIMITS)
    if poll_mode == "stream" or upload == "stream" or transport == "websocket":
        limits["heartbeat_interval_ms"] = 10000
        limits["stream_max_duration_ms"] = 45000
    if resumable:
        limits["resume_grace_ms"] = 30000
    out = {"status": 200, "poll_mode": poll_mode, "limits": limits}
    if upload:
        out["upload_stream_mode"] = upload
    if transport:
        out["transport"] = transport
    if resumable:
        out["resumable"] = True
    if batch_resume:
        out["batch_resume"] = True
    if req.get("meta"):
        out["meta"] = req["meta"]
    return out


def check_connect():
    f = load("connect.json")
    for c in f["cases"]:
        where = f"connect.json/{c['name']}"
        try:
            req = json.loads(c["request_body"]) if c["request_body"] else {}
        except json.JSONDecodeError:
            check(c["response"] == {"status": 400}, where, "malformed JSON must answer 400")
            continue
        if not isinstance(req, dict) or req.get("protocol_version") != 1:
            check(c["response"] == {"status": 426}, where, "wrong or missing protocol_version must answer 426")
            continue
        want = negotiate(c["server"], req)
        check(c["response"] == want, where, f"response {c['response']} != {want}")


# ---- PROTOCOL.md §14 ----

def check_reliable():
    f = load("reliable.json")
    for c in f["recv"]:
        where = f"reliable.json recv/{c['name']}"
        data = bytes.fromhex(c["data_hex"])
        r, off = c["recv_offset"], c["off"]
        if off > r:
            want = ("gap", "", r)
        elif off + len(data) <= r:
            want = ("duplicate", "", r)
        else:
            d = data[r - off:]
            want = ("deliver", d.hex(), r + len(d))
        check((c["result"], c["delivered_hex"], c["new_recv_offset"]) == want, where, f"want {want}")
    for c in f["ack"]:
        where = f"reliable.json ack/{c['name']}"
        if c["ack"] > c["send_offset"]:
            want = ("bad_ack", 0)
        elif c["ack"] <= c["acked_offset"]:
            want = ("ignore", c["acked_offset"])
        else:
            want = ("advance", c["ack"])
        check((c["result"], c["new_acked_offset"]) == want, where, f"want {want}")
    for c in f["resume_range"]:
        where = f"reliable.json resume_range/{c['name']}"
        want = c["acked_offset"] <= c["peer_recv"] <= c["send_offset"]
        check(c["accept"] == want, where, f"want {want}")
    for c in f["offset_header"]:
        where = f"reliable.json offset_header/{c['name']}"
        vals = c["values"]
        ok = len(vals) == 1 and vals[0].isascii() and vals[0].isdigit() and int(vals[0]) < 2 ** 64
        check(c["valid"] == ok, where, f"valid should be {ok}")
        if ok:
            check(c.get("value", 0) == int(vals[0]), where, "value mismatch")
    for c in f["resume_messages"]:
        where = f"reliable.json resume_messages/{c['name']}"
        keys = {"resume_request": {"protocol_version", "recv_offset"},
                "resume_response": {"resumed", "recv_offset"}}[c["kind"]]
        check(set(c["json"]) == keys, where, f"fields must be {sorted(keys)}")


# ---- YAMUX_PROFILE.md ----

def check_yamux():
    f = load("yamux.json")
    for c in f["frames"]:
        where = f"yamux.json frames/{c['name']}"
        hdr = struct.pack(">BBHII", c["version"], c["type"], c["flags"], c["stream_id"], c["length"])
        check((hdr + bytes.fromhex(c["payload_hex"])).hex() == c["hex"], where, "encoding does not match")
        check(c["version"] == 0, where, "version must be 0")
        if c["type"] == 0:
            check(c["length"] == len(bytes.fromhex(c["payload_hex"])), where, "Data length must equal payload size")
        else:
            check(c["payload_hex"] == "", where, "only Data frames carry a payload")
        if c["type"] in (2, 3):
            check(c["stream_id"] == 0, where, "Ping and GoAway use stream 0")
    ops = set(f["ops"])
    for sc in f["scenarios"]:
        where = f"yamux.json scenarios/{sc['name']}"
        check(sc["reference_role"] in ("client", "server"), where, "reference_role")
        for i, st in enumerate(sc["steps"]):
            check(st["op"] in ops, f"{where} step {i}", f"unknown op {st['op']}")


def main():
    for fn in (check_frames, check_ws, check_connect, check_reliable, check_yamux):
        fn()
    if failures:
        print("\n".join(failures))
        print(f"{len(failures)} failure(s)")
        return 1
    print("all vectors consistent with the specification")
    return 0


if __name__ == "__main__":
    sys.exit(main())
