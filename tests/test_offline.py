"""Offline checks only; no network requests, Raspberry Pi or AWS needed."""
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import main

NORMAL = {"time": "TEST-OFFLINE", "group_id": "demo-group",
          "student_id": "s0000001 s0000002", "device_id": "demo-rpi5",
          "cpu_temperature": 45.0, "cpu_usage": 5.0, "ram_usage": 40.0,
          "disk_usage": 20.0, "throttled": "0x0"}


class EdgeTests(unittest.TestCase):
    def setUp(self):
        main.last_alert.clear()

    def test_normal(self):
        self.assertEqual(main.detect_anomalies(NORMAL), {})

    def test_thresholds_and_flags(self):
        for field, threshold in main.CONFIG["thresholds"].items():
            with self.subTest(field=field):
                self.assertIn(field, main.detect_anomalies(dict(NORMAL, **{field: threshold})))
        self.assertIn("throttled", main.detect_anomalies(dict(NORMAL, throttled="0x1")))
        self.assertNotIn("throttled", main.detect_anomalies(dict(NORMAL, throttled="0x10000")))

    def test_cooldown(self):
        data = dict(NORMAL, cpu_temperature=76.0)
        anomalies = main.detect_anomalies(data)
        with patch.object(main, "send_line") as send:
            for _ in range(3):
                main.process_alert(data, anomalies, test=True)
            self.assertEqual(send.call_count, 1)
            self.assertIn("模擬告警", send.call_args.args[0])
            self.assertIn(NORMAL["student_id"], send.call_args.args[0])

    def test_test_mode_no_aws(self):
        with patch.object(main, "collect_telemetry", return_value=NORMAL.copy()), \
             patch.object(main, "publish_aws") as aws, \
             patch.object(main, "send_line") as send:
            self.assertTrue(main.run_cycle(test=True))
            aws.assert_not_called()
            send.assert_called_once()

    def test_normal_publish_no_line(self):
        with patch.object(main, "collect_telemetry", return_value=NORMAL.copy()), \
             patch.object(main, "publish_aws") as aws, \
             patch.object(main, "send_line") as send:
            self.assertTrue(main.run_cycle())
            aws.assert_called_once()
            send.assert_not_called()


class LambdaTests(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        class Duplicate(Exception):
            pass
        self.db.exceptions.ConditionalCheckFailedException = Duplicate
        fake = types.SimpleNamespace(client=lambda service: self.db)
        spec = importlib.util.spec_from_file_location("test_lambda", ROOT / "aws/lambda_function.py")
        self.module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"boto3": fake}):
            spec.loader.exec_module(self.module)

    def test_health(self):
        self.assertEqual(self.module.lambda_handler(NORMAL, None)["message"], "Data stored successfully")
        kwargs = self.db.put_item.call_args.kwargs
        self.assertEqual(kwargs["Item"]["student_id"], {"S": NORMAL["student_id"]})
        self.assertEqual(kwargs["ConditionExpression"], "attribute_not_exists(#t)")

    def test_list_conversion(self):
        event = NORMAL.copy()
        del event["student_id"]
        event["student_ids"] = ["s0000001", "s0000002"]
        self.module.lambda_handler(event, None)
        self.assertEqual(self.db.put_item.call_args.kwargs["Item"]["student_id"], {"S": NORMAL["student_id"]})

    def test_legacy_and_duplicate(self):
        event = {"time": "TEST-LEGACY", "student_id": "TEST", "temperature": 25.5, "humidity": 65}
        self.assertEqual(self.module.lambda_handler(event, None)["message"], "Data stored successfully")
        self.assertEqual(self.db.put_item.call_args.kwargs["Item"]["humidity"], {"N": "65"})
        self.db.put_item.side_effect = self.db.exceptions.ConditionalCheckFailedException()
        self.assertEqual(self.module.lambda_handler(event, None)["message"], "Duplicate ignored")


if __name__ == "__main__":
    unittest.main()
