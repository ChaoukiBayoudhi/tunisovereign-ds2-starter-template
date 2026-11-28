"""PharmaSovereign-TN simulator v1 (Track 2).

Generates signed cold-chain temperature readings (TEMP) and GS1 scans (SCAN),
reproducible with --seed. Anomaly injection comes later (J3).
"""
import argparse
import csv
import hashlib
import hmac
import math
import os
import random
from datetime import datetime, timedelta

from dotenv import load_dotenv

load_dotenv()

# Real node codes and governorates from seed_data
NODES = [
    {"node_code": "TUN-DEP-01", "governorate": "Tunis"},
    {"node_code": "TUN-HOP-01", "governorate": "Tunis"},
    {"node_code": "SFA-HOP-01", "governorate": "Sfax"},
    {"node_code": "JEN-HOP-01", "governorate": "Jendouba"},
    {"node_code": "TAT-HOP-01", "governorate": "Tataouine"},
]

# Real batches from seed_data (PCT manifest)
BATCHES = [
    {"gtin": "6199010000118", "lot_number": "LOT-INS-2026A", "governorate": "Sfax"},
    {"gtin": "6199010000286", "lot_number": "LOT-VAC-2026B", "governorate": "Jendouba"},
    {"gtin": "6199010000354", "lot_number": "LOT-ONC-2026C", "governorate": "Tunis"},
    {"gtin": "6199010000422", "lot_number": "LOT-DIA-2026D", "governorate": "Tataouine"},
]

FIELDS = ["node_code", "governorate", "metric_type", "value", "iso_timestamp",
          "gtin", "lot_number", "signature_hmac", "is_anomaly"]


def sign(secret, node_code, governorate, metric_type, value, iso_ts, gtin="", lot_number=""):
    """HMAC-SHA256 over a fixed string, gtin and lot_number included (A's rule).
    The gRPC server (J2) must rebuild exactly the same string."""
    payload = f"{node_code}|{governorate}|{metric_type}|{value:.2f}|{iso_ts}|{gtin}|{lot_number}"
    return hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()


def make_packet(secret, node, metric_type, value, iso, gtin="", lot_number=""):
    return {
        "node_code": node["node_code"],
        "governorate": node["governorate"],
        "metric_type": metric_type,
        "value": value,
        "iso_timestamp": iso,
        "gtin": gtin,
        "lot_number": lot_number,
        "signature_hmac": sign(secret, node["node_code"], node["governorate"],
                               metric_type, value, iso, gtin, lot_number),
        "is_anomaly": 0,
    }


def generate(seed, hours, interval_min, start, secret, scan_every_min=120):
    rng = random.Random(seed)
    steps = int(hours * 60 / interval_min)
    scan_step = max(1, scan_every_min // interval_min)
    packets = []

    for node in NODES:
        base = 5.0 + rng.uniform(-0.3, 0.3)  # fridge setpoint in the 2-8 C range
        batch = next((b for b in BATCHES if b["governorate"] == node["governorate"]), None)

        for i in range(steps):
            ts = start + timedelta(minutes=i * interval_min)
            hour = ts.hour + ts.minute / 60.0
            diurnal = 1.2 * math.sin(2 * math.pi * (hour - 6) / 24.0)  # day/night cycle
            temp = round(base + diurnal + rng.gauss(0, 0.25), 2)
            iso = ts.isoformat()

            packets.append(make_packet(secret, node, "TEMP", temp, iso))

            if batch and i % scan_step == 0:  # scan consistent with the PCT manifest
                packets.append(make_packet(secret, node, "SCAN", 1.0, iso,
                                           batch["gtin"], batch["lot_number"]))

    packets.sort(key=lambda p: (p["iso_timestamp"], p["node_code"], p["metric_type"]))
    return packets


def send_packets(packets, target):
    """Stream all packets to the gRPC server (client-streaming StreamTelemetry)."""
    import sys

    import grpc

    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                    "grpc_service"))
    import tunisovereign_pb2 as pb2
    import tunisovereign_pb2_grpc as pb2_grpc

    def gen():
        for p in packets:
            yield pb2.TelemetryPacket(
                node_code=p["node_code"], governorate=p["governorate"],
                metric_type=p["metric_type"], value=p["value"],
                iso_timestamp=p["iso_timestamp"], signature_hmac=p["signature_hmac"],
                gtin=p["gtin"], lot_number=p["lot_number"])

    with grpc.insecure_channel(target) as channel:
        stub = pb2_grpc.TelemetryIngestServiceStub(channel)
        ack = stub.StreamTelemetry(gen())
    print(f"sent={len(packets)} accepted={ack.accepted_count} "
          f"anomaly_triggered={ack.anomaly_triggered} agent_thread_id={ack.agent_thread_id!r}")


def main():
    parser = argparse.ArgumentParser(description="PharmaSovereign-TN simulator v1")
    parser.add_argument("--send", action="store_true", help="stream packets to the gRPC server")
    parser.add_argument("--target", default="localhost:50051", help="gRPC server address")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--hours", type=float, default=24)
    parser.add_argument("--interval-min", type=int, default=5)
    parser.add_argument("--start", default="2026-12-01T00:00:00+00:00")
    parser.add_argument("--out", help="write packets to this CSV file")
    args = parser.parse_args()

    secret = os.environ.get("GRPC_HMAC_SECRET", "dev-hmac-secret")
    start = datetime.fromisoformat(args.start)
    packets = generate(args.seed, args.hours, args.interval_min, start, secret)

    temps = [p["value"] for p in packets if p["metric_type"] == "TEMP"]
    scans = [p for p in packets if p["metric_type"] == "SCAN"]
    print(f"seed={args.seed} packets={len(packets)} temp={len(temps)} scans={len(scans)}")
    print(f"temperature min={min(temps):.2f} max={max(temps):.2f} (expected between 2 and 8)")
    for p in packets[:3]:
        print(p)

    if args.out:
        with open(args.out, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(packets)
        print(f"written: {args.out}")

    if args.send:
        send_packets(packets, args.target)


if __name__ == "__main__":
    main()
