import sqlite3
from datetime import date, timedelta
from flask import Flask, render_template, request, redirect, url_for, abort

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
    units = conn.execute("SELECT * FROM units ORDER BY id DESC").fetchall()
    conn.close()
    return render_template("index.html", units=units)


@app.route("/units/add", methods=["GET", "POST"])
def add_unit():
    if request.method == "POST":
        conn = get_db()
        conn.execute(
            "INSERT INTO units (brand, model, btu, customer, location, install_date) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                request.form["brand"],
                request.form["model"],
                request.form.get("btu") or None,
                request.form.get("customer"),
                request.form.get("location"),
                request.form.get("install_date"),
            ),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("home"))
    return render_template("add_unit.html")
@app.route("/units/<int:unit_id>", methods=["GET", "POST"])
def unit_detail(unit_id):
    conn = get_db()
    unit = conn.execute("SELECT * FROM units WHERE id = ?", (unit_id,)).fetchone()
    if unit is None:
        conn.close()
        abort(404)

    if request.method == "POST":
        service_date = request.form.get("service_date") or date.today().isoformat()
        next_due = request.form.get("next_due")
        if not next_due:
            next_due = (date.fromisoformat(service_date) + timedelta(days=180)).isoformat()

        conn.execute(
            "INSERT INTO services (unit_id, service_date, work_done, next_due) "
            "VALUES (?, ?, ?, ?)",
            (unit_id, service_date, request.form.get("work_done"), next_due),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("unit_detail", unit_id=unit_id))

    services = conn.execute(
        "SELECT * FROM services WHERE unit_id = ? ORDER BY service_date DESC",
        (unit_id,),
    ).fetchall()
    conn.close()
    return render_template("unit_detail.html", unit=unit, services=services)

@app.route("/due")
def due():
    conn = get_db()
    rows = conn.execute("""
        SELECT u.id, u.brand, u.model, u.customer, u.location, s.next_due
        FROM units u
        JOIN services s ON s.unit_id = u.id
        WHERE s.id = (
            SELECT id FROM services
            WHERE unit_id = u.id
            ORDER BY service_date DESC, id DESC
            LIMIT 1
        )
        ORDER BY s.next_due
    """).fetchall()

    never_serviced = conn.execute("""
        SELECT u.* FROM units u
        LEFT JOIN services s ON s.unit_id = u.id
        WHERE s.id IS NULL
    """).fetchall()
    conn.close()

    today = date.today()
    overdue, this_week, later = [], [], []
    for r in rows:
        if not r["next_due"]:
            continue
        days_left = (date.fromisoformat(r["next_due"]) - today).days
        item = {**dict(r), "days_left": days_left}
        if days_left < 0:
            overdue.append(item)
        elif days_left <= 7:
            this_week.append(item)
        else:
            later.append(item)

    return render_template(
        "due.html",
        overdue=overdue,
        this_week=this_week,
        later=later,
        never_serviced=never_serviced,
    )

if __name__ == "__main__":
    init_db()
    app.run(debug=True)