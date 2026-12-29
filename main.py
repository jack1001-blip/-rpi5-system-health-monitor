#!/usr/bin/env python3
import argparse
import datetime
import json
import logging
import os
import shutil
import ssl
import subprocess
import threading
import time
import urllib.request
from pathlib import Path


BASE = Path(__file__).resolve().parent
# 本地設定檔不納入版控；環境變數優先於 .env。
def read_env_file(path):
    values = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip(chr(34) + chr(39))
    return values


ENV = read_env_file(BASE / ".env")


def setting(name, default=None):
    return os.getenv(name, ENV.get(name, default))


def required_setting(name):
    value = setting(name)
    if not value or value.startswith("YOUR_"):
        raise RuntimeError(f"Please configure {name}")
    return value


def credential_path(name):
    path = Path(required_setting(name)).expanduser()
    return str(path if path.is_absolute() else BASE / path)


CONFIG_PATH = BASE / "config.json"
CONFIG = json.loads(
    (CONFIG_PATH if CONFIG_PATH.is_file() else BASE / "config.example.json")
    .read_text(encoding="utf-8")
)

(BASE / "logs").mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(
            BASE / "logs" / "monitor.log",
            encoding="utf-8"
        )
    ]
)

last_alert = {}


def read_cpu():
    def snapshot():
        with open("/proc/stat") as f:
            values = list(map(int, f.readline().split()[1:9]))
        return sum(values), values[3] + values[4]

    total1, idle1 = snapshot()
    time.sleep(1)
    total2, idle2 = snapshot()

    delta = total2 - total1

    if delta <= 0:
        raise RuntimeError("Invalid CPU sample")

    return round(
        100 * (1 - (idle2 - idle1) / delta), 2
    )


def read_ram():
    values = {}

    with open("/proc/meminfo") as f:
        for line in f:
            key, value = line.split(":", 1)
            values[key] = int(value.split()[0])

    return round(
        100 * (
            1 - values["MemAvailable"] / values["MemTotal"]
        ), 2
    )


def collect_telemetry():
    temperature = float(
        Path("/sys/class/thermal/thermal_zone0/temp")
        .read_text().strip()
    ) / 1000

    disk = shutil.disk_usage("/")

    throttled = subprocess.check_output(
        ["vcgencmd", "get_throttled"],
        text=True,
        timeout=5
    ).strip().split("=")[1]

    return {
        "time": datetime.datetime.now()
            .astimezone().isoformat(),
        "group_id": CONFIG["group_id"],
        "student_id": " ".join(CONFIG["student_ids"]),
        "device_id": CONFIG["device_id"],
        "cpu_temperature": round(temperature, 2),
        "cpu_usage": read_cpu(),
        "ram_usage": read_ram(),
        "disk_usage": round(
            100 * disk.used / disk.total, 2
        ),
        "throttled": throttled
    }


def detect_anomalies(data):
    anomalies = {}

    for key, limit in CONFIG["thresholds"].items():
        if data[key] >= limit:
            anomalies[key] = (
                f"{key}: {data[key]} >= {limit}"
            )

    flags = int(data["throttled"], 16)

    if flags & 0xF:
        anomalies["throttled"] = (
            f"Current system flags: {data['throttled']}"
        )

    return anomalies


def publish_aws(data):
    from awsiot import mqtt5_client_builder
    from awscrt import mqtt5

    connected = threading.Event()
    stopped = threading.Event()

    def on_success(event):
        logging.info("AWS CONNECTION SUCCESS")
        connected.set()

    def on_failure(event):
        logging.error("AWS CONNECTION FAILED: %s", type(event.exception).__name__)

    def on_stopped(event):
        stopped.set()

    client = mqtt5_client_builder.mtls_from_path(
        endpoint=required_setting("AWS_IOT_ENDPOINT"),
        cert_filepath=credential_path("AWS_IOT_CERT"),
        pri_key_filepath=credential_path("AWS_IOT_KEY"),
        ca_filepath=credential_path("AWS_IOT_CA"),
        client_id=required_setting("AWS_IOT_CLIENT_ID"),
        on_lifecycle_connection_success=on_success,
        on_lifecycle_connection_failure=on_failure,
        on_lifecycle_stopped=on_stopped
    )

    client.start()

    try:
        if not connected.wait(15):
            raise TimeoutError("AWS connection timeout")

        packet = mqtt5.PublishPacket(
            topic=required_setting("AWS_IOT_TOPIC"),
            payload=json.dumps(data),
            qos=mqtt5.QoS.AT_LEAST_ONCE
        )

        result = client.publish(packet).result(15)
        reason = result.puback.reason_code

        if int(reason) >= 128:
            raise RuntimeError(f"MQTT rejected: {reason}")

        logging.info("AWS PUBLISH SUCCESS: PubAck=%s", reason)

    finally:
        client.stop()
        stopped.wait(5)


def load_line_config():
    return (
        required_setting("LINE_CHANNEL_ACCESS_TOKEN"),
        required_setting("LINE_USER_ID")
    )


def send_line(text):
    token, user_id = load_line_config()

    body = json.dumps({
        "to": user_id,
        "messages": [
            {"type": "text", "text": text}
        ]
    }).encode("utf-8")

    request = urllib.request.Request(
        "https://api.line.me/v2/bot/message/push",
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        },
        method="POST"
    )

    with urllib.request.urlopen(
        request,
        timeout=10,
        context=ssl.create_default_context()
    ) as response:

        if response.status != 200:
            raise RuntimeError(
                f"LINE HTTP status: {response.status}"
            )

        logging.info("LINE PUSH SUCCESS: HTTP 200")


def process_alert(data, anomalies, test=False):
    if not anomalies:
        logging.info("SYSTEM STATUS: NORMAL")
        return

    now = time.monotonic()
    cooldown = CONFIG["alert_cooldown_seconds"]

    pending = {
        key: message
        for key, message in anomalies.items()
        if key not in last_alert
        or now - last_alert[key] >= cooldown
    }

    if not pending:
        logging.info("ALERT SUPPRESSED: cooldown active")
        return

    title = (
        "【TEST】系統異常告警測試"
        if test else
        "⚠️ 系統健康異常告警"
    )

    message = "\n".join([
        title,
        f"組別：第 {data['group_id']} 組",
        f"組員：{data['student_id']}",
        f"裝置：{data['device_id']}",
        f"時間：{data['time']}",
        f"CPU 溫度：{data['cpu_temperature']} °C",
        f"CPU 使用率：{data['cpu_usage']}%",
        f"RAM 使用率：{data['ram_usage']}%",
        f"磁碟使用率：{data['disk_usage']}%",
        f"降頻旗標：{data['throttled']}",
        "異常項目：",
        *pending.values()
    ])

    if test:
        message += "\n此為模擬告警，非真實硬體異常。"

    send_line(message)

    for key in pending:
        last_alert[key] = time.monotonic()


def run_cycle(test=False):
    data = collect_telemetry()

    if test:
        data["cpu_temperature"] = (
            CONFIG["thresholds"]["cpu_temperature"] + 1
        )

    logging.info(
        "TELEMETRY: %s",
        json.dumps(data, ensure_ascii=False)
    )

    anomalies = detect_anomalies(data)
    success = True

    if not test:
        try:
            publish_aws(data)
        except Exception as exc:
            logging.error("AWS FAILED: %s", type(exc).__name__)
            success = False
    else:
        logging.info("TEST MODE: AWS upload skipped")

    try:
        process_alert(data, anomalies, test)
    except Exception as exc:
        logging.error("LINE FAILED: %s", type(exc).__name__)
        success = False

    return success


def main():
    parser = argparse.ArgumentParser()

    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--once", action="store_true")
    modes.add_argument("--loop", action="store_true")
    modes.add_argument("--test-alert", action="store_true")

    args = parser.parse_args()

    if args.test_alert:
        return 0 if run_cycle(test=True) else 1

    if args.once:
        return 0 if run_cycle() else 1

    try:
        while True:
            start = time.monotonic()

            try:
                run_cycle()
            except Exception as exc:
                logging.error(
                    "MONITOR FAILED: %s",
                    type(exc).__name__
                )

            elapsed = time.monotonic() - start

            time.sleep(max(
                0,
                CONFIG["monitor_interval_seconds"] - elapsed
            ))

    except KeyboardInterrupt:
        logging.info("MONITOR STOPPED")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
