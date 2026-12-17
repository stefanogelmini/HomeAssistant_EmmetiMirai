"""
Standalone smoke-test for emmeti_mirai – runs WITHOUT Home Assistant.

Usage (from the parent of a folder named ``emmeti_mirai``; needs pymodbus):
    python -m emmeti_mirai.test_integration [--host 192.168.1.100 --port 502 --slave 1]

The test:
    1. Imports the HA-independent modules
    2. Checks MODBUS_REGISTERS consistency (fields, keys, addresses, bounds)
    3. Tests encode/decode round-trips and block layout
    4. Replays a register snapshot read from a real EH1015DC-F (2026-11-29)
       and checks decoded values, derived values and write validation
    5. Optionally reads a real device (if --host is provided; read-only)
"""

import argparse
import sys

# ── 1. Import check ──────────────────────────────────────────────────────────
try:
    from emmeti_mirai.const import (
        MINUTES_PER_DAY,
        MODBUS_REGISTERS,
        OPERATING_STATES,
        REGISTERS_BY_ENTITY_TYPE,
        REGISTERS_BY_KEY,
    )
    from emmeti_mirai.derived import compute_derived
    from emmeti_mirai.modbus_client import (
        _BLOCKS,
        MAX_BLOCK_SIZE,
        _decode_value,
        _encode_value,
        _word_count,
        decode_blocks,
        validate_write,
    )

    print("[OK] All modules imported successfully")
except ImportError as e:
    print(f"[FAIL] Import error: {e}")
    sys.exit(1)

errors: list[str] = []


def check(cond: bool, msg: str) -> None:
    if not cond:
        errors.append(msg)


def finish_section(ok_msg: str) -> None:
    if errors:
        print("[FAIL]")
        for e in errors:
            print(f"       {e}")
        sys.exit(1)
    print(f"[OK] {ok_msg}")


# ── 2. Register consistency check ────────────────────────────────────────────
REQUIRED_FIELDS = {
    "key",
    "name",
    "register",
    "register_type",
    "data_type",
    "scale",
    "offset",
    "unit",
    "device_class",
    "state_class",
    "entity_type",
    "writable",
}
REGISTER_TYPES = {"holding", "input", "coil", "discrete_input", "derived"}
DATA_TYPES = {"int16", "uint16", "int32", "uint32", "float32", "bool"}
ENTITY_TYPES = {"sensor", "binary_sensor", "number", "select", "switch", "time"}

seen_keys: set[str] = set()
seen_addresses: dict[tuple[str, int], str] = {}
for reg in MODBUS_REGISTERS:
    k = reg.get("key", "<missing>")
    missing = REQUIRED_FIELDS - reg.keys()
    check(not missing, f"Register '{k}' missing fields: {missing}")
    if missing:
        continue
    check(k not in seen_keys, f"Duplicate key: '{k}'")
    seen_keys.add(k)
    check(reg["register_type"] in REGISTER_TYPES, f"{k}: bad register_type")
    check(reg["data_type"] in DATA_TYPES, f"{k}: bad data_type")
    check(reg["entity_type"] in ENTITY_TYPES, f"{k}: bad entity_type")
    check(reg.get("poll", "fast") in ("fast", "slow"), f"{k}: bad poll")
    check(reg.get("category") in (None, "config", "diagnostic"), f"{k}: bad category")
    if reg["register_type"] == "derived":
        check(reg["register"] is None and not reg["writable"], f"{k}: derived must be read-only")
        continue
    for i in range(_word_count(reg["data_type"])):
        slot = (reg["register_type"], reg["register"] + i)
        check(
            slot not in seen_addresses,
            f"{k}: address {slot[1]} already used by {seen_addresses.get(slot)}",
        )
        seen_addresses[slot] = k
    if reg["writable"]:
        check(reg["register_type"] in ("holding", "coil"), f"{k}: writable but not holding/coil")
        check(reg.get("poll") == "slow", f"{k}: writable parameters must be polled 'slow'")
    if reg["entity_type"] in ("number", "time"):
        check("min_value" in reg and "max_value" in reg, f"{k}: number/time needs min/max")
        check(reg.get("min_value", 0) <= reg.get("max_value", 0), f"{k}: min > max")
    if reg["entity_type"] == "time":
        check(0 <= reg["min_value"] and reg["max_value"] < MINUTES_PER_DAY, f"{k}: bad time range")
    if reg["entity_type"] == "select":
        check(bool(reg.get("options")), f"{k}: select needs options")
    for ref_field in ("min_key", "max_key"):
        ref = reg.get(ref_field)
        if ref:
            check(ref in REGISTERS_BY_KEY, f"{k}: {ref_field} '{ref}' does not exist")

check(
    REGISTERS_BY_KEY["stato_funzionamento"]["options"] == OPERATING_STATES,
    "stato_funzionamento options out of sync",
)
_counts = {t: len(v) for t, v in REGISTERS_BY_ENTITY_TYPE.items()}
finish_section(f"{len(MODBUS_REGISTERS)} registers validated - entity types: {_counts}")

# ── 3. Encode / decode round-trip and block layout ───────────────────────────
TEST_CASES = [
    ("bool", True, 1, "big"),
    ("bool", False, 1, "big"),
    ("int16", -153, 0.1, "big"),
    ("int16", 20.3, 0.1, "big"),
    ("uint16", 400, 0.1, "big"),
    ("int32", -80000, 1, "big"),
    ("uint32", 80000, 1, "big"),
    ("uint32", 8627088, 1, "little"),
    ("float32", 3.14159, 1, "big"),
]
for dtype, original, scale, order in TEST_CASES:
    words = _encode_value(original, dtype, scale, 0, order)
    decoded = _decode_value(words, dtype, scale, 0, order)
    if dtype == "bool":
        ok = bool(decoded) == bool(original)
    else:
        ok = abs(decoded - original) < abs(original * 0.001) + 0.001
    check(ok, f"{dtype}/{order}: {original} -> {words} -> {decoded}")
check(_encode_value(20.3, "int16", 0.1) == [203], "encode must round, not truncate")
check(
    _decode_value([0xA390, 0x0083], "uint32", 1, 0, "little") == 8627088, "little word order decode"
)

# SMART-MT rejects long reads (exception 3 at 65 registers, 46 verified OK)
check(MAX_BLOCK_SIZE <= 46, f"MAX_BLOCK_SIZE {MAX_BLOCK_SIZE} > 46 is rejected by the device")
for poll, blocks in _BLOCKS.items():
    for start, count in blocks:
        check(count <= MAX_BLOCK_SIZE, f"{poll} block {start}+{count} too large")
    covered = {a for s, c in blocks for a in range(s, s + c)}
    for reg in MODBUS_REGISTERS:
        if reg["register_type"] == "holding" and reg.get("poll", "fast") == poll:
            check(reg["register"] in covered, f"{reg['key']} not covered by {poll} blocks")
finish_section(
    "Encode/decode round-trips and block layout "
    f"(fast {_BLOCKS['fast']}, slow {_BLOCKS['slow']})"
)

# ── 4. Replay of a real register snapshot ────────────────────────────────────
# address:value (signed int16) read from an EH1015DC-F on 2026-11-29 ~20:40,
# unit in standby (outdoor 4.0 °C, DHW 55.6 °C, compressor band F4 active).
SNAPSHOT = dict(tuple(map(int, item.split(":"))) for item in """
8970:556 8971:0 8972:0 8973:0 8974:0 8975:0 8976:77 8977:78 8978:79 8979:80 8980:81 8981:82
8982:83 8983:1 8984:0 8985:40 8986:89 8987:56 8988:556 8989:0 8990:0 8991:92 8992:257 8993:194
8994:110 8995:0 8996:97 8997:97 8998:0 8999:0 9000:0 9001:0 9002:0 9003:0 9004:0 9005:0 9006:0
9007:1 9008:340 9009:10 9010:11 9011:12 9012:13 9013:14 9014:15 9015:16 9016:0 9017:6 9018:0
9019:0 9020:0 9021:0 9022:0 9023:0 9024:-23664 9025:131 9026:-19004 9027:388 9028:-27503
9029:40 9030:31 9031:32 9032:33 9033:3933 9034:0 9035:9 9036:0 9037:17380 9038:133 9039:40
9040:41 9041:0 9042:43 9043:0 9044:45 9045:0 9046:17 9047:9 9048:95 9049:0 9050:51 9051:52
9075:0 9076:0 9077:1 9078:1 9079:40 9080:81 9081:82 9082:40 9083:110 9084:310 9085:1 9086:110
9087:89 9088:1 9089:4 9090:1 9091:340 9092:16 9093:110 9094:0 9095:0 9096:0 9097:0 9098:0
9099:0 9100:0 9101:0 9102:0 9103:0 9104:0 9105:0 9106:0 9107:0 9108:1 9109:0 9110:0 9111:0
9112:0 9113:0 9114:0 16400:0 16401:2 16402:3 16403:4 16404:0 16405:1 16406:1 16407:3 16408:2
16409:0 16410:1 16411:0 16412:0 16413:0 16414:15 16415:16 16416:17 16417:18 16418:19
16419:20 16420:21 16421:22 16422:23 16423:24 16424:25 16425:26 16426:27 16427:28 16428:0
16429:0 16430:0 16431:32 16432:33 16433:0 16434:0 16435:0 16436:100 16437:38 16438:540
16439:300 16440:1170 16441:10 16442:2 16443:200 16444:570 16445:300 16446:645 16447:350
16448:1125 16449:240 16450:200 16451:540 16452:140 16453:690 16454:130 16455:1070 16456:150
16457:58 16458:11 16459:420 16460:11 16461:570 16462:11 16463:1200 16464:4 16465:10
16466:120 16467:50 16468:-80 16469:170 16470:130 16471:40 16472:0 16473:0 16474:180
16475:400 16476:450 16477:70 16478:0 16479:5 16480:0 16481:20 16482:-3000 16483:10 16484:3
16490:91 16491:92 16492:395 16493:520 16494:1080 16495:500 16496:490 16497:10 16498:550
16499:300 16500:1 16501:550 16502:0 16503:5 16504:4 16505:5 16506:30 16507:600 16508:15
16509:120 16510:11 16511:12 16512:13 16513:1 16514:170 16515:20 16516:30 16517:18 16518:19
16519:3 16520:50 16521:50 16522:30 16523:24 16524:25 16525:1 16526:20 16527:40 16528:10
16529:30 16530:50 16531:32 16532:33 16533:1345 16534:200 16535:36
""".split())

data: dict = {}
for _poll, blocks in _BLOCKS.items():
    raw = {s: [SNAPSHOT.get(a, 0) & 0xFFFF for a in range(s, s + c)] for s, c in blocks}
    data.update(decode_blocks(raw))
data.update(compute_derived(data))

EXPECTED = {
    "t_esterna": 4.0,
    "t_acqua_uscita": 8.9,
    "t_acqua_entrata": 5.6,
    "t_acs_raw": 55.6,
    "ore_compressore": 3933,
    "l502_freq_max_compressore": 4,
    "uscita_204": 0,
    "c500_comfort_inizio": 540,
    "setpoint_comfort": 30.0,
    "c503_attenuazione": 1.0,
    "setpoint_heat_p3": 35.0,
    "c508_heat_p3_ora": 645,
    "setpoint_cool_p4": 15.0,
    "c519_f1_potenza": 11,
    "c520_f2_ora": 420,
    "c522_f3_ora": 570,
    "c524_f4_ora": 1200,
    "c525_f4_potenza": 4,
    "c553_cc_heat_max": 12.0,
    "c555_cc_heat_riduzione": -8.0,
    "c600_riferimento_limitazione": 0,
    "pot_max_limitazione": 5,
    "c700_acs1_ora": 395,
    "acs_temp1": 52.0,
    "c702_acs2_ora": 1080,
    "acs_mantenimento": 49.0,
    "c706_acs_target_modulazione": 55.0,
    "c707_acs_velocita": 30.0,
    "c715_antilegionella_temp": 60.0,
    "c717_antilegionella_ora": 120,
    "c801_set_dewpoint": 17.0,
    "c803_diff_setpoint_powerboost": 3.0,
    "c900_generatore_secondario": 3,
    "c904_prezzo_energia": 0.24,
    "c905_prezzo_generatore": 0.25,
    "c906_efficienza_generatore": 95,
    "c000_antigelo": 1,
    "c126_fattore_potenza_termica": 1.0,
    "c301_potenza_minima_calcolo": 200,
    "stato_funzionamento": "standby",
    "compressore_attivo": False,
    "allarme_attivo": False,
    "delta_t_acqua": 3.3,
}
for key, want in EXPECTED.items():
    got = data.get(key)
    if isinstance(want, float):
        check(got is not None and abs(got - want) < 1e-6, f"replay {key}: got {got}, want {want}")
    else:
        check(got == want, f"replay {key}: got {got!r}, want {want!r}")
check(compute_derived({})["stato_funzionamento"] is None, "state must be unknown without data")
missing_keys = {r["key"] for r in MODBUS_REGISTERS} - data.keys()
check(not missing_keys, f"replay: keys without a value: {sorted(missing_keys)}")

# Write validation against the snapshot
for key, value, should_pass in [
    ("setpoint_heat_p4", 35.0, True),  # = P3, allowed
    ("setpoint_heat_p4", 36.0, False),  # above P3 (max_key)
    ("setpoint_heat_p1", 41.0, False),  # above manual range 14–40
    ("c510_heat_p4_ora", 600, False),  # before P3 time 10:45 (min_key)
    ("c510_heat_p4_ora", 1140, True),
    ("acs_mantenimento", 56.0, False),  # manual max 55
    ("c600_riferimento_limitazione", 2, False),
    ("pot_max_limitazione", 5, False),  # read-only until its scale is verified
    ("t_esterna", 5.0, False),  # measurement
]:
    try:
        validate_write(key, value, data)
        passed = True
    except ValueError:
        passed = False
    check(passed == should_pass, f"validate_write({key}, {value}) -> {passed}, want {should_pass}")
finish_section(f"Snapshot replay: {len(EXPECTED)} values, derived values and write rules")

# ── 4b. SDM120 meter (optional, same bus) ────────────────────────────────────
import struct  # noqa: E402

from emmeti_mirai.sdm120 import SDM120_BLOCKS, SDM120_REGISTERS, decode_sdm120  # noqa: E402

check(
    SDM120_BLOCKS == [(0, 2), (6, 2), (12, 2), (30, 2), (70, 6), (342, 2)],
    f"SDM120 blocks {SDM120_BLOCKS}",
)
check(
    len({r["key"] for r in SDM120_REGISTERS}) == len(SDM120_REGISTERS), "SDM120 duplicate keys"
)
_sdm_values = {0: 232.62, 6: 16.11, 12: -1234.5, 30: 0.99, 70: 50.0, 72: 56078.5, 74: 14160.33, 342: 70238.83}
_sdm_raw: dict[int, list[int]] = {}
for _start, _count in SDM120_BLOCKS:
    _words: list[int] = []
    for _a in range(_start, _start + _count, 2):
        _words += list(struct.unpack(">HH", struct.pack(">f", _sdm_values[_a])))
    _sdm_raw[_start] = _words
_sdm = decode_sdm120(_sdm_raw, lambda w: _decode_value(w, "float32", 1, 0))
for _reg in SDM120_REGISTERS:
    _want = _sdm_values[_reg["register"]]
    _got = _sdm.get(_reg["key"])
    check(_got is not None and abs(_got - _want) < 0.01, f"SDM120 {_reg['key']}: {_got} != {_want}")
check(decode_sdm120({}, lambda w: 0.0) == {}, "SDM120 with no answer must give no values")
finish_section(f"SDM120: {len(SDM120_REGISTERS)} values in {len(SDM120_BLOCKS)} requests")

# ── 5. Live device test (optional, read-only) ────────────────────────────────
parser = argparse.ArgumentParser(description="Emmeti Mirai smoke test")
parser.add_argument("--host", default=None)
parser.add_argument("--port", type=int, default=502)
parser.add_argument("--slave", type=int, default=1)
args = parser.parse_args()

if args.host:
    try:
        from emmeti_mirai.modbus_client import EmmetiModbusClient

        client = EmmetiModbusClient(args.host, args.port, args.slave)
        if client.test_connection():
            print(f"[OK] Connected to {args.host}:{args.port} slave={args.slave}")
            live = client.read_all()
            print(f"[OK] Read {len(live)} register(s):")
            for key, val in sorted(live.items()):
                print(f"       {key:40s} = {val}")
        else:
            print(f"[WARN] Could not connect to {args.host}:{args.port} – check device")
        client.close()
    except Exception as exc:
        print(f"[FAIL] Live test exception: {exc}")
        sys.exit(1)
else:
    print("[SKIP] No --host provided, skipping live device test")

print("\nAll tests passed")
