"""Cross-component tests of capture identity, manual annotations and inference."""

import copy
import hashlib
import json
import unittest

from kinet import core, dataset, learning, runtime, synthetic
from kinet.workspace import Workspace, decode, encode


class RecordingSession(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recording = synthetic.generate(seed=29, sequences=4, seconds=2)
        cls.workspace = Workspace(cls.recording)

    def test_canonical_source_id_and_dataset_provenance(self):
        w = self.workspace
        self.assertEqual(w.source_id, hashlib.sha256(w.json.encode()).hexdigest())
        self.assertEqual(w.source_id, Workspace(core.loads(w.export("csv"), "csv")).source_id)
        self.assertEqual(w.data["source_id"], w.source_id)
        self.assertEqual(decode(w.export("dataset")), w.data)
        dataset.validate(w.data)
        with self.assertRaises(ValueError):
            w.group("__unknown__")

    def test_manual_interval_is_source_bound_and_non_destructive(self):
        w = Workspace(self.recording)
        label = dict(seq="S001", start_ns=0, end_ns=1_234_000_000, text="Turn · 转向")
        obj = {**w.label_file(), "labels": [label]}
        self.assertEqual(w.replace_labels(obj, 0), {"labels": [label], "revision": 1})
        self.assertEqual(decode(w.export("labels")), obj)
        with self.assertRaisesRegex(ValueError, "changed"):
            w.replace_labels(obj, 0)
        with self.assertRaises(ValueError):
            w.replace_labels({**obj, "source_id": "0" * 64}, 1)
        for bad in (dict(seq="foo"), dict(start_ns=False), dict(start_ns=1_234_000_001),
                    dict(end_ns=2_100_000_000), dict(start_ns=-1), dict(text="   "),
                    dict(text="bad\ninput"), dict(text="a" * 101), dict(bonus="extra")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                w.replace_labels({**obj, "labels": [{**label, **bad}]}, 1)
        with self.assertRaises(ValueError):
            w.replace_labels({**obj, "labels": [label, label]}, 1)
        self.assertEqual(w.label_file(), obj)
        self.assertEqual(w.revision, 1)
        self.assertEqual(w.data, self.workspace.data)

    def test_report_matches_standalone_evaluation_and_independent_inference(self):
        w = self.workspace
        report = w.report
        self.assertEqual(report["metrics"], learning.evaluate(learning.fit(w.data), w.data))
        self.assertEqual(len(report["samples"]), report["metrics"]["test_samples"])
        errors = []
        for sample in report["samples"]:
            self.assertIn(sample["seq"], w.data["split"]["test"])
            i = sample["t_ns"] // 50_000_000
            result = w.infer(sample["seq"], i)
            self.assertEqual(result["delta_m"], sample["prediction"])
            self.assertEqual(result["bundle_sha256"], report["bundle_sha256"])
            errors.append(sum((x - y) ** 2 for x, y in zip(result["delta_m"], sample["target"])))
        self.assertAlmostEqual((sum(errors) / len(errors)) ** .5, report["metrics"]["rmse_m"])

    def test_external_bundle_does_not_require_local_training(self):
        w = Workspace(self.recording)
        source = Workspace(self.recording)
        self.assertGreater(source.training["metrics"]["train_samples"], 0)
        bundle = decode(source.export("bundle"))
        with self.assertRaises(ValueError):
            w.infer("S001", 5)
        for i in (True, -1, 0, 3, 4, 50):
            with self.subTest(i=i), self.assertRaises(ValueError):
                w.infer("S001", i, bundle)
        result = w.infer("S001", 5, bundle)
        self.assertEqual(result["delta_m"], runtime.predict(bundle, w.group("S001")[1:6]))
        bad = copy.deepcopy(bundle)
        bad["matrix"][0][0] += .5
        with self.assertRaises(ValueError):
            w.infer("S001", 5, bad)
        self.assertFalse(w.summary()["trained"])
        with self.assertRaises(ValueError):
            w.export("model")

    def test_artifact_decoder_fails_closed(self):
        for token in ('{"x":1,"x":2}', '1e1000', 'NaN', 'Infinity', '"\\ud800"', '[' * 1200):
            with self.subTest(token=token[:10]), self.assertRaises(ValueError):
                decode(token)
        self.assertEqual(decode(encode({"value": None})), {"value": None})
        self.assertEqual(json.loads(encode({"text": "普通数据"})), {"text": "普通数据"})
