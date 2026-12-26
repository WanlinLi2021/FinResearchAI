
import sqlite3
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "financials.db"


def initialize_database():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DB_PATH)

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS financial_statements (
                company TEXT NOT NULL,
                fiscal_year INTEGER NOT NULL,
                revenue REAL NOT NULL,
                cost_of_goods_sold REAL NOT NULL,
                current_assets REAL NOT NULL,
                current_liabilities REAL NOT NULL,
                net_income REAL NOT NULL,
                beginning_equity REAL NOT NULL,
                ending_equity REAL NOT NULL,
                PRIMARY KEY (company, fiscal_year)
            )
        """)

        records = [
            (
                "DemoTech", 2025,
                1000000, 600000,
                500000, 250000,
                120000, 750000, 850000
            ),
            (
                "DemoTech", 2024,
                900000, 570000,
                420000, 240000,
                95000, 650000, 750000
            ),
            (
                "FinBank", 2025,
                2000000, 1100000,
                900000, 600000,
                240000, 1400000, 1600000
            )
        ]

        connection.executemany("""
            INSERT OR IGNORE INTO financial_statements
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, records)

        connection.commit()

        count = connection.execute(
            "SELECT COUNT(*) FROM financial_statements"
        ).fetchone()[0]

        print(f"Database initialized: {DB_PATH}")
        print(f"Total financial records: {count}")

    finally:
        connection.close()


if __name__ == "__main__":
    initialize_database()
