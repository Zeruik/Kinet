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
    def test_rfc_temperature(self):
        # RFC 8428 section 2, compact temperature example with inherited base name.
        raw = b'[{"bn":"urn:dev:ow:10e2073a01080063","u":"Cel","t":1.276020076e+09,"v":23.5},' \
              b'{"u":"Cel","t":1.276020091e+09,"v":23.6}]'
        p = senml.loads(raw)
        self.assertEqual([r.capture_ns for r in p.readings], [1276020076*10**9, 1276020091*10**9])
        self.assertEqual(p.readings[-1].value, Decimal("23.6"))
        self.assertEqual(p.readings[-1].name, "urn:dev:ow:10e2073a01080063")
        with self.assertRaisesRegex(ValueError, "timing"):
            list(senml.replay(p, as_of_ns=ORIGIN))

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
        early = list(senml.replay(p, as_of_ns=cutoff))
        self.assertEqual([row["n"] for row in early], [7, 10, 10, 12, 12])
        late = list(senml.replay(p, after_ns=cutoff, as_of_ns=ORIGIN+10**9))
        self.assertEqual([row["n"] for row in late], [11, 11, 14])
        altered = RAW.replace(b'0.375', b'999.9').replace(b'21.5', b'-8')
        changed = load(altered, dict(evidence(), source_sha256=hashlib.sha256(altered).hexdigest()))
        self.assertNotEqual(p.source_sha256, changed.source_sha256)
        self.assertEqual(early, list(senml.replay(changed, as_of_ns=cutoff)))
        self.assertNotEqual(late, list(senml.replay(changed, after_ns=cutoff, as_of_ns=ORIGIN+10**9)))
        for end in (True, 2**63, -1, 1.2, ORIGIN//10**9, ORIGIN//10**6):
            with self.assertRaises(ValueError):
                list(senml.replay(p, as_of_ns=end))

    def test_projection_never_fills_a_missing_axis(self):
        kw = dict(frame="world_xy", device="imu", x="desk:ax", y="desk:ay", as_of_ns=ORIGIN+10**9)
        self.assertEqual([e["n"] for e in senml.imu(load(), **kw)["events"]], [10, 11, 12])
        for key, value in [("frame", "local"), ("x", "desk:ay"), ("y", "room:air"),
                           ("x", "wrong"), ("as_of_ns", ORIGIN)]:
            with self.assertRaises(ValueError):
                senml.imu(load(), **dict(kw, **{key: value}))
        log = evidence()
        log["records"][2][1] = str(ORIGIN+3_000_000)
        with self.assertRaisesRegex(ValueError, "must agree"):
            senml.imu(load(log=log), **kw)
