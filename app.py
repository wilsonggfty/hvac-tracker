import sqlite3
from flask import Flask

app = Flask(__name__)
DATABASE = "tracker.db"


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS units (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            brand TEXT NOT NULL,
            model TEXT NOT NULL,
            btu INTEGER,
            customer TEXT,
            location TEXT,
            install_date TEXT
        );

        CREATE TABLE IF NOT EXISTS services (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            unit_id INTEGER NOT NULL,
            service_date TEXT NOT NULL,
            work_done TEXT,
            next_due TEXT,
            FOREIGN KEY (unit_id) REFERENCES units (id)
        );
    """)

    count = conn.execute("SELECT COUNT(*) FROM units").fetchone()[0]
    if count == 0:
        conn.executemany(
            "INSERT INTO units (brand, model, btu, customer, location, install_date) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [
                ("Daitsu", "Artic DS-12KZ", 12000, "Test customer", "Lisboa", "2026-12-04"),
                ("Silver", "IPACC18", 18000, "Test customer", "Lisboa", "2026-12-04"),
            ],
        )
    conn.commit()
    conn.close()


@app.route("/")
def home():
    conn = get_db()
    units = conn.execute("SELECT * FROM units").fetchall()
    conn.close()

    html = "<h1>HVAC Maintenance Tracker</h1><ul>"
    for u in units:
        html += f"<li>{u['brand']} {u['model']} - {u['btu']} BTU - {u['location']}</li>"
    html += "</ul>"
    return html


if __name__ == "__main__":
    init_db()
    app.run(debug=True)