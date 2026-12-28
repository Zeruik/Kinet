"""RFC 8428 subset, invalid input, provenance and visibility isolation."""
import json
from decimal import Decimal, localcontext
import hashlib
import unittest

from kinet import senml
from examples.room import RAW, ORIGIN, evidence


def load(raw=RAW, log=None):
    return senml.loads(raw, timing=json.dumps(log if log is not None else evidence()).encode())


class PackTests(unittest.TestCase):
    def test_relative_humidity_and_unknown_delivery(self):
        raw = b'[{"bn":"room","bt":1735689600,"bu":"%RH","bv":50,"v":-50},{"t":1,"v":50}]'
        p = senml.loads(raw)
        self.assertEqual([r.value for r in senml.loads(senml.export(p)).readings], [0, 100])
        for bad in [raw.replace(b"-50", b"-50.01"), raw.replace(b":50}", b":51}"),
                    raw.replace(b"%RH", b"%"), raw.replace(b"%RH", b"RH")]:
            with self.assertRaises(ValueError):
                senml.loads(bad)
        log = evidence()
        for row in log["records"]:
            row[2] = None
        unknown = load(log=log)
        args = dict(as_of_ns=ORIGIN+10**9, expected_timing_sha256=unknown.timing_sha256)
        self.assertFalse(list(senml.replay(unknown, **args)))
        with self.assertRaisesRegex(ValueError, "No visible"):
            senml.window(unknown, **args)
        with self.assertRaisesRegex(ValueError, "No complete"):
            senml.imu(unknown, frame="world_xy", device="desk", x="desk:ax", y="desk:ay", **args)
        for invalid in (None, "0"*64):
            args["expected_timing_sha256"] = invalid
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                list(senml.replay(load(), **args))
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                senml.imu(load(), frame="world_xy", device="desk", x="desk:ax", y="desk:ay", **args)

    def test_saved_evidence_and_disclosure(self):
        log = json.dumps(evidence()).encode()
        pin = hashlib.sha256(log).hexdigest()
        p = senml.loads(RAW, timing=log, expected_timing_sha256=pin)
        args = dict(as_of_ns=ORIGIN+24_000_000, expected_timing_sha256=pin)
        limited = senml.window(p, **args)
        self.assertNotIn(pin.encode(), limited)
        self.assertNotIn(p.source_sha256.encode(), limited)
        self.assertTrue(all(set(row) == {"n", "bt", "t", "u", "v"} for row in json.loads(limited)))
        self.assertEqual(len(senml.loads(limited).readings), 5)
        self.assertEqual(len(senml.loads(senml.window(
            p, after_ns=args["as_of_ns"], as_of_ns=ORIGIN+35_000_000,
            expected_timing_sha256=pin)).readings), 2)
        with self.assertRaisesRegex(ValueError, "No visible"):
            senml.window(p, as_of_ns=ORIGIN, expected_timing_sha256=pin)
        with self.assertRaisesRegex(ValueError, "Missing"):
            senml.loads(RAW, expected_timing_sha256=pin)
        with self.assertRaisesRegex(ValueError, "timing"):
            senml.window(senml.loads(RAW), as_of_ns=ORIGIN, expected_timing_sha256=None)
        moved = evidence()
        for row in moved["records"][3:5]:
            row[2] = str(ORIGIN+13_000_000)
        changed = json.dumps(moved).encode()
        other = senml.loads(RAW, timing=changed)
        self.assertEqual(p.source_sha256, other.source_sha256)
        self.assertEqual(len(list(senml.replay(other, **dict(args, expected_timing_sha256=other.timing_sha256)))), 7)
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            senml.loads(RAW, timing=changed, expected_timing_sha256=pin)
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            senml.window(other, **args)

    def test_exact_limits_and_expanded_export(self):
        def records(n, prefix="d"):
            first = '{"bn":"' + prefix + '","bt":268435456,"bu":"Cel","t":0,"v":1}'
            return ("[" + first + "".join(',{"v":1,"t":%d}' % k for k in range(1, n)) + "]").encode()

        full = records(4096)
        self.assertEqual(len(senml.loads(full).readings), 4096)
        with self.assertRaisesRegex(ValueError, "4096"):
            senml.loads(records(4097))
        self.assertEqual(len(senml.loads(full.ljust(1048576)).readings), 4096)
        with self.assertRaises(ValueError):
            senml.loads(full.ljust(1048577))
        log = json.dumps(evidence()).encode()
        self.assertEqual(len(senml.loads(RAW, timing=log.ljust(1048576)).readings), 12)
        with self.assertRaises(ValueError):
            senml.loads(RAW, timing=log.ljust(1048577))
        for cut in (1, 3, 16, 128):
            with self.assertRaises(ValueError):
                senml.loads(RAW, timing=log[:-cut])
        with self.assertRaisesRegex(ValueError, "128|name"):
            senml.loads(records(1, "x"*129))
        self.assertEqual(len(senml.loads(records(1, "x"*128)).readings), 1)

    def test_known_fields_and_epoch_limits(self):
        for key in (b"ct", b"bct", b"vlo"):
            with self.assertRaisesRegex(ValueError, "numeric measurements"):
                senml.loads(RAW.replace(b'"v":21.5', b'"v":21.5,"'+key+b'":"text"'))
        last = b'[{"n":"t","u":"Cel","t":9223372036.854775807,"v":1}]'
        self.assertEqual(senml.loads(last).readings[0].capture_ns, 2**63-1)
        with self.assertRaises(ValueError):
            senml.loads(last.replace(b"807", b"808"))
        with self.assertRaises(ValueError):
            senml.loads(last.replace(b"9223372036.854775807", b"268435455.999999999"))

    def test_rfc_temperature(self):
        # RFC 8428 section 2, compact temperature example with inherited base name.
        raw = b'[{"bn":"urn:dev:ow:10e2073a01080063","u":"Cel","t":1.276020076e+09,"v":23.5},' \
              b'{"u":"Cel","t":1.276020091e+09,"v":23.6}]'
        p = senml.loads(raw)
        self.assertEqual([r.capture_ns for r in p.readings], [1276020076*10**9, 1276020091*10**9])
        self.assertEqual(p.readings[-1].value, Decimal("23.6"))
        self.assertEqual(p.readings[-1].name, "urn:dev:ow:10e2073a01080063")
        with self.assertRaisesRegex(ValueError, "timing"):
            list(senml.replay(p, expected_timing_sha256=p.timing_sha256, as_of_ns=ORIGIN))

    def test_bases_and_nanosecond_boundary(self):
        raw = b'[{"bn":"a","bu":"Cel","bt":268435457,"t":-1,"bv":20.1,"v":2.03},' \
              b'{"t":-0.999999999,"v":3.04},{"bn":"b","bv":0,"u":"m/s2","v":2}]'
        with localcontext() as c:
            c.prec = 3
            rows = senml.loads(raw).readings
        self.assertEqual(rows[1].capture_ns, senml.MIN_TIME+1)
        self.assertEqual(rows[1].value, Decimal("23.14"))
        self.assertEqual(rows[-1].unit, "m/s2")
        self.assertEqual(rows[-1].value, 2)
        self.assertEqual(load().readings[1].capture_ns, ORIGIN+1)

    def test_extensions(self):
        extended = RAW.replace(b'"bn":"room:"', b'"other":99,"bn":"room:"', 1)
        p = senml.loads(extended)
        self.assertEqual(p.ignored, 1)
        with self.assertRaises(ValueError):
            senml.export(p)
        with self.assertRaises(ValueError):
            senml.loads(extended.replace(b'"other"', b'"other_"'))

    def test_invalid_record_or_pack(self):
        for data in (b"[]", RAW[:-3], RAW+b"{}", RAW+b"\xff", b"x"*(senml.LIMIT+1),
                     RAW.replace(b'"bver":10', b'"bver":11'),
                     RAW.replace(b'"bt":1735689600', b'"bt":0'),
                     RAW.replace(b'"v":21.5', b'"v":21.5,"v":3'),
                     RAW.replace(b'"v":21.5', b'"vs":"21"'),
                     RAW.replace(b'"v":21.5', b'"v":true'),
                     RAW.replace(b'"v":21.5', b'"v":NaN'),
                     RAW.replace(b'"v":21.5', b'"v":1e99999'),
                     RAW.replace(b'"Cel"', b'"C"'),
                     RAW.replace(b'"room:"', b'"/room:"'),
                     RAW.replace(b'0.000000001', b'0.0000000001'),
                     RAW.replace(b'"t":0.5,', b'"t":0,'),
                     RAW.replace(b'"u":"Cel"', b'"u":"m/s2"')):
            with self.subTest(prefix=data[:48]), self.assertRaises(ValueError):
                senml.loads(data)

    def test_source_and_timing_binding(self):
        for raw in (RAW+b" ", senml.export(load())):
            with self.assertRaisesRegex(ValueError, "source"):
                load(raw)
        for k, v in [("clock", "device"), ("origin_ns", ORIGIN), ("records", []),
                     ("predictor", ""), ("source_sha256", "0"*64)]:
            with self.subTest(field=k), self.assertRaises(ValueError):
                load(log=dict(evidence(), **{k: v}))
        for field, value in [(0, True), (0, 10), (1, str(ORIGIN)), (2, str(ORIGIN+1)),
                             (2, ORIGIN+1), (2, "0"+str(ORIGIN))]:
            log = evidence()
            log["records"][4][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                load(log=log)

    def test_window_has_no_future_metadata(self):
        p = load()
        cutoff = ORIGIN+24_000_000
        early = list(senml.replay(p, expected_timing_sha256=p.timing_sha256, as_of_ns=cutoff))
        self.assertEqual([row["n"] for row in early], [7, 10, 10, 12, 12])
        late = list(senml.replay(p, expected_timing_sha256=p.timing_sha256, after_ns=cutoff, as_of_ns=ORIGIN+10**9))
        self.assertEqual([row["n"] for row in late], [11, 11, 21, 14, 22])
        altered = RAW.replace(b'0.375', b'999.9').replace(b'21.5', b'-8')
        changed = load(altered, dict(evidence(), source_sha256=hashlib.sha256(altered).hexdigest()))
        self.assertNotEqual(p.source_sha256, changed.source_sha256)
        self.assertEqual(early, list(senml.replay(changed, expected_timing_sha256=changed.timing_sha256, as_of_ns=cutoff)))
        self.assertNotEqual(late, list(senml.replay(changed, expected_timing_sha256=changed.timing_sha256, after_ns=cutoff, as_of_ns=ORIGIN+10**9)))
        for end in (True, 2**63, -1, 1.2, ORIGIN//10**9, ORIGIN//10**6):
            with self.assertRaises(ValueError):
                list(senml.replay(p, expected_timing_sha256=p.timing_sha256, as_of_ns=end))

    def test_projection_never_fills_a_missing_axis(self):
        kw = dict(expected_timing_sha256=load().timing_sha256, frame="world_xy", device="imu", x="desk:ax", y="desk:ay", as_of_ns=ORIGIN+10**9)
        self.assertEqual([e["n"] for e in senml.imu(load(), **kw)["events"]], [10, 11, 12])
        for key, value in [("frame", "local"), ("x", "desk:ay"), ("y", "room:air"),
                           ("x", "wrong"), ("as_of_ns", ORIGIN)]:
            with self.assertRaises(ValueError):
                senml.imu(load(), **dict(kw, **{key: value}))
        log = evidence()
        log["records"][2][1] = str(ORIGIN+3_000_000)
        with self.assertRaisesRegex(ValueError, "must agree"):
            senml.imu(load(log=log), **dict(kw, expected_timing_sha256=load(log=log).timing_sha256))
