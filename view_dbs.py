r"""
Utility to view the contents of all 5 isolated microservice databases.
Run: ..\.venv\Scripts\python.exe view_dbs.py
"""
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent

DATABASES = [
    ("Catalogue Service", ROOT / "services" / "catalogue_service" / "data" / "catalogue.db"),
    ("Cart Service", ROOT / "services" / "cart_service" / "data" / "cart.db"),
    ("Orders Service", ROOT / "services" / "order_service" / "data" / "orders.db"),
    ("Payments Service", ROOT / "services" / "payment_service" / "data" / "payments.db"),
    ("Notification Service", ROOT / "services" / "notification_service" / "data" / "notifications.db"),
]

def print_separator(char="=", length=75):
    print(char * length)

def main():
    print_separator("=")
    print("🔍 INSPECTING ALL 5 ISOLATED MICROSERVICE DATABASES")
    print_separator("=")

    for name, db_path in DATABASES:
        print(f"\n📦 {name.upper()}")
        print(f"   File Path: {db_path}")

        if not db_path.exists():
            print("   ⚠️  Database file not yet created (service has not run yet).")
            continue

        conn = sqlite3.connect(db_path)
        cur = conn.cursor()

        # Get list of tables
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';")
        tables = [row[0] for row in cur.fetchall()]

        if not tables:
            print("   ℹ️  No tables found in this database.")
        else:
            for table in tables:
                cur.execute(f"SELECT COUNT(*) FROM {table}")
                count = cur.fetchone()[0]
                print(f"   📊 Table: [{table}]  (Total Rows: {count})")

                # Print up to 3 sample rows
                cur.execute(f"SELECT * FROM {table} LIMIT 3")
                rows = cur.fetchall()
                if rows:
                    col_names = [desc[0] for desc in cur.description]
                    print(f"      Columns: {', '.join(col_names)}")
                    for r in rows:
                        print(f"      ➔ {r}")
        conn.close()
        print_separator("-")

if __name__ == "__main__":
    main()
