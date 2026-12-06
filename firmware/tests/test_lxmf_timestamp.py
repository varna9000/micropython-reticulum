# LXMF outbound timestamp float64 wire encoding (host-side).
#
# Reference Python LXMF packs LXMessage.timestamp as a msgpack float64 (0xCB),
# because CPython's time.time() returns a float. MicroPython's time.time()
# returns an int, which umsgpack previously encoded as uint32 (0xCE) — causing
# strictly typed clients such as ReTiCA / ReticaMsgr (Swift) to prove the RNS
# packet and then drop the LXMF payload in LXMessage.unpack.
#
# umsgpack.Float64 converts integer timestamps directly into IEEE-754 binary64
# bytes so 32-bit-float MicroPython ports (ESP32) never lose 1-second accuracy.
#
# Run:  python3 firmware/tests/test_lxmf_timestamp.py

import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: F401
import importlib

umsgpack = importlib.import_module("urns.umsgpack")
lxmf = importlib.import_module("urns.lxmf")
LXMessage = lxmf.LXMessage


class _DummyDest:
    def __init__(self, h):
        self.hash = h

    def sign(self, data):
        return b"\x22" * 64


def test_float64_int_encoding_matches_ieee754():
    samples = (
        0, 1, -1, 2, 3, 42, 1000,
        1700000000, 1796594720, 1796594721, 1796594722, 1796595999,
        (1 << 52) - 1, (1 << 53) - 1, -1796594721,
    )
    for n in samples:
        got = umsgpack.packb(umsgpack.Float64(n))
        exp = b"\xcb" + struct.pack(">d", float(n))
        assert got == exp, "Float64(%d): %s != %s" % (n, got.hex(), exp.hex())
        val = umsgpack.unpackb(got)
        assert isinstance(val, float) and val == float(n)


def test_lxmessage_pack_emits_float64_timestamp_for_int():
    msg = LXMessage(
        destination=_DummyDest(b"\xaa" * 16),
        source=_DummyDest(b"\xbb" * 16),
        content="hi",
        title="",
    )
    msg.timestamp = 1796594721  # odd 31-bit Unix int (would round on float32!)
    msg.pack()
    raw_payload = msg.packed[16 + 16 + 64:]
    assert raw_payload[0] == 0x94
    assert raw_payload[1] == 0xCB
    assert raw_payload[2:10] == struct.pack(">d", 1796594721.0)
    unpacked = umsgpack.unpackb(raw_payload)
    assert isinstance(unpacked[0], float) and unpacked[0] == 1796594721.0


def test_lxmessage_pack_stamped_preserves_float64_and_hash():
    msg = LXMessage(
        destination=_DummyDest(b"\xaa" * 16),
        source=_DummyDest(b"\xbb" * 16),
        content="stamped",
        title="",
    )
    msg.timestamp = 1796594723
    msg.outbound_ticket = b"\x55" * 16
    msg.pack()
    raw_payload = msg.packed[16 + 16 + 64:]
    assert raw_payload[0] == 0x95  # 5-element array with stamp
    assert raw_payload[1] == 0xCB
    assert raw_payload[2:10] == struct.pack(">d", 1796594723.0)
    unpacked_msg = LXMessage.unpack_from_bytes(msg.packed)
    assert unpacked_msg.hash == msg.hash
    assert unpacked_msg.timestamp == 1796594723.0


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok " + t.__name__)
    print("\n%d passed" % len(tests))
