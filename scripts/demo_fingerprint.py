"""
Describe the demo data in a SQLite database: rows per table, and a hash of their
contents without the times, which depend on when it was seeded. Two computers
with the same line have the same data. Usage: demo_fingerprint.py reliefnet.db
"""

import hashlib
import sqlite3
import sys

TABLES = ("institutions", "relief_providers", "relief_resources", "community_reports", "verification_records",
          "relief_assignments", "relief_deliveries", "delivery_items", "flood_simulations")
TIMES = ("_at", "_time", "_updated", "_date")

db = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
digest, counts = hashlib.sha256(), []
for table in TABLES:
    columns = [c[1] for c in db.execute(f"PRAGMA table_info({table})") if not c[1].endswith(TIMES)]
    rows = db.execute(f"SELECT {', '.join(f'"{c}"' for c in sorted(columns))} FROM {table} ORDER BY id").fetchall()
    digest.update(repr((table, rows)).encode())
    counts.append(f"{table} {len(rows)}")
print(f"::notice title=Demo data::{digest.hexdigest()[:16]} ({', '.join(counts)})")
