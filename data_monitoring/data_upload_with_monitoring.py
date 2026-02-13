import argparse
import csv
import io
import os
import sqlite3

from flask import Flask, jsonify, request


REQUIRED_COLUMNS = [
    'vendor_id',
    'tpep_pickup_datetime',
    'tpep_dropoff_datetime',
    'passenger_count',
    'trip_distance',
    'pickup_longitude',
    'pickup_latitude',
    'rate_code_id',
    'store_and_fwd_flag',
    'dropoff_longitude',
    'dropoff_latitude',
    'payment_type',
    'fare_amount',
    'extra',
    'mta_tax',
    'tip_amount',
    'tolls_amount',
    'improvement_surcharge',
    'total_amount',
]


def normalize_columns(headers):
    renames = {
        "vendorid": "vendor_id",
        "ratecodeid": "rate_code_id",
        "rate_codeid": "rate_code_id",
    }
    normalized_headers = []
    for header in headers:
        h = header.strip().lower().replace(" ", "_")
        normalized_headers.append(renames.get(h, h))
    return normalized_headers


def connect_db(path):
    conn = sqlite3.connect(path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS trips (
            vendor_id TEXT,
            tpep_pickup_datetime TEXT,
            tpep_dropoff_datetime TEXT,
            passenger_count REAL,
            trip_distance REAL,
            rate_code_id INTEGER,
            store_and_fwd_flag TEXT,
            pulocationid INTEGER,
            dolocationid INTEGER,
            payment_type TEXT,
            fare_amount REAL,
            extra REAL,
            mta_tax REAL,
            tip_amount REAL,
            tolls_amount REAL,
            improvement_surcharge REAL,
            total_amount REAL
        )
        """
    )
    conn.commit()
    return conn


def parse_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_int(value):
    try:
        if value is None or value == "":
            return None
        return int(float(value))
    except (TypeError, ValueError):
        return None


def validate_row(row):
    errors = []

    # Basic presence checks
    for col in REQUIRED_COLUMNS:
        if col not in row:
            errors.append(f"missing column: {col}")

    # Type and range checks
    passenger_count = parse_float(row.get("passenger_count"))
    if passenger_count is None or passenger_count < 0 or passenger_count % 1 != 0:
        errors.append("passenger_count must be a non-negative integer")

    trip_distance = parse_float(row.get("trip_distance"))
    if trip_distance is None or trip_distance < 0:
        errors.append("trip_distance must be non-negative")

    rate_code_id = parse_int(row.get("rate_code_id"))
    if rate_code_id is not None and rate_code_id not in [1, 2, 3, 4, 5, 6]:
        errors.append("rate_code_id must be one of 1-6")

    store_and_fwd_flag = (row.get("store_and_fwd_flag") or "").upper()
    if store_and_fwd_flag not in ["Y", "N", ""]:
        errors.append("store_and_fwd_flag must be Y or N")

    for money_col in [
        "fare_amount",
        "extra",
        "mta_tax",
        "tip_amount",
        "tolls_amount",
        "improvement_surcharge",
        "total_amount",
    ]:
        v = parse_float(row.get(money_col))
        if v is None or v < 0:
            errors.append(f"{money_col} must be non-negative")

    # Relationship checks
    payment_type = (row.get("payment_type") or "").strip().lower()
    payment_type_code = parse_int(payment_type)
    tip_amount = parse_float(row.get("tip_amount")) or 0.0
    if (payment_type == "cash" or payment_type_code == 2) and tip_amount > 0:
        errors.append("tip_amount must be 0 for cash payments")

    return (len(errors) == 0), errors


def build_app(db_path):
    app = Flask(__name__)

    @app.route("/upload", methods=["POST"])
    def upload():
        if "file" not in request.files:
            return jsonify({"error": "file is required"}), 400

        file = request.files["file"]
        if not file.filename:
            return jsonify({"error": "filename is required"}), 400

        reader = csv.reader(io.TextIOWrapper(file.stream, encoding="utf-8", errors="replace", newline=""))
        try:
            headers = next(reader)
        except StopIteration:
            return jsonify({"error": "empty file"}), 400

        headers = normalize_columns(headers)
        missing = [c for c in REQUIRED_COLUMNS if c not in headers]
        if missing:
            return jsonify({"error": "missing columns", "details": missing}), 400

        rows = []
        errors = []
        row_count = 0

        for idx, values in enumerate(reader, start=2):
            row_count += 1
            if row_count > 10000:
                return jsonify({"error": "batch too large", "limit": 10000}), 413

            row = dict(zip(headers, values))
            ok, row_errors = validate_row(row)
            if not ok:
                errors.append({"row": idx, "errors": row_errors})
                if len(errors) > 50:
                    break
            rows.append(row)

        if errors:
            return jsonify({"error": "validation failed", "details": errors}), 400

        conn = connect_db(db_path)
        cur = conn.cursor()
        insert_sql = (
            "INSERT INTO trips (vendor_id, tpep_pickup_datetime, tpep_dropoff_datetime, passenger_count, "
            "trip_distance, rate_code_id, store_and_fwd_flag, pulocationid, dolocationid, payment_type, "
            "fare_amount, extra, mta_tax, tip_amount, tolls_amount, improvement_surcharge, total_amount) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        )

        for row in rows:
            cur.execute(
                insert_sql,
                (
                    row.get("vendor_id"),
                    row.get("tpep_pickup_datetime"),
                    row.get("tpep_dropoff_datetime"),
                    parse_float(row.get("passenger_count")),
                    parse_float(row.get("trip_distance")),
                    parse_int(row.get("rate_code_id")),
                    row.get("store_and_fwd_flag"),
                    parse_int(row.get("pulocationid")),
                    parse_int(row.get("dolocationid")),
                    row.get("payment_type"),
                    parse_float(row.get("fare_amount")),
                    parse_float(row.get("extra")),
                    parse_float(row.get("mta_tax")),
                    parse_float(row.get("tip_amount")),
                    parse_float(row.get("tolls_amount")),
                    parse_float(row.get("improvement_surcharge")),
                    parse_float(row.get("total_amount")),
                ),
            )

        conn.commit()
        conn.close()

        return jsonify({"status": "ok", "rows_inserted": len(rows)}), 201

    @app.route("/rows", methods=["GET"])
    def rows_count():
        conn = connect_db(db_path)
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM trips")
        count = cur.fetchone()[0]
        conn.close()
        return jsonify({"rows": count}), 200

    return app


def main():
    parser = argparse.ArgumentParser(description="Simple data monitoring service for NYC Taxi data.")
    parser.add_argument("--db", default="data_monitoring/trips.db", help="Path to SQLite database.")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind.")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind.")
    args = parser.parse_args()

    os.makedirs(os.path.dirname(args.db), exist_ok=True)
    app = build_app(args.db)
    app.run(host=args.host, port=args.port, debug=False)


if __name__ == "__main__":
    main()
