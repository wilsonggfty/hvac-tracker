"""AVAC Tracker: installation, commissioning and maintenance of HVAC units."""

import os
import sqlite3
from datetime import date

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   send_from_directory, url_for)

from calc import add_days, delta_t, due_status, extra_gas

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__, instance_relative_config=True)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-me"),
    DATABASE=os.path.join(BASE_DIR, "obras.db"),
    APP_NAME="AVAC Tracker",
    COMPANY_LOGO=None,  # file name inside the instance/ folder, e.g. "logo.jpg"
)
# Local, private settings (company name, logo) live in instance/config.py,
# which is not committed to Git. See config.example.py.
app.config.from_pyfile("config.py", silent=True)

MAINTENANCE_INTERVAL_DAYS = 180  # next maintenance 6 months after a service
VACUUM_TARGET_MICRONS = 500      # common target; check the manufacturer's manual

UNIT_TYPES = ["Split mural", "Conduta", "Cassete", "Chão-teto", "Multi-split", "VRF", "Outro"]
DUCT_TYPES = ["Chapa galvanizada", "Flexível", "Painel pré-isolado", "Outro"]
OUTLET_TYPES = ["Grelha", "Difusor", "Linear", "Outro"]


# ---------------------------------------------------------------- database

def get_db():
    """One connection per request, stored in Flask's `g` object."""
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    with app.app_context():
        db = get_db()
        with open(os.path.join(BASE_DIR, "schema.sql"), encoding="utf-8") as f:
            db.executescript(f.read())
        db.commit()


def get_or_404(sql, args):
    row = get_db().execute(sql, args).fetchone()
    if row is None:
        abort(404)
    return row


# ---------------------------------------------------------------- branding

@app.context_processor
def inject_branding():
    """Make the app name and logo available in every template."""
    return {
        "app_name": app.config["APP_NAME"],
        "has_logo": bool(app.config.get("COMPANY_LOGO")),
    }


@app.route("/logo")
def company_logo():
    logo = app.config.get("COMPANY_LOGO")
    if not logo:
        abort(404)
    return send_from_directory(app.instance_path, logo)


# ---------------------------------------------------------------- form helpers

def text(name):
    value = request.form.get(name, "").strip()
    return value or None


def num(name):
    """Read a number from the form; accepts '2,5' as well as '2.5'."""
    value = request.form.get(name, "").strip().replace(",", ".")
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        return None


@app.template_filter("n")
def format_number(value, unit=""):
    if value is None or value == "":
        return "—"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return f"{value} {unit}".strip()


# ---------------------------------------------------------------- due logic

def compute_due():
    """Group units by when their next maintenance is due.

    Units with services use the latest service's next_due date.
    Units with no services yet are due 6 months after their latest commissioning.
    """
    db = get_db()
    today = date.today()
    groups = {"overdue": [], "this_week": [], "later": []}

    from_services = db.execute("""
        SELECT u.id, u.brand, u.model, u.room, st.name AS site_name, s.next_due
        FROM units u
        JOIN sites st ON st.id = u.site_id
        JOIN services s ON s.unit_id = u.id
        WHERE s.id = (
            SELECT id FROM services
            WHERE unit_id = u.id AND next_due IS NOT NULL
            ORDER BY service_date DESC, id DESC
            LIMIT 1
        )
    """).fetchall()

    from_commissioning = db.execute("""
        SELECT u.id, u.brand, u.model, u.room, st.name AS site_name,
               MAX(c.date) AS last_commissioning
        FROM units u
        JOIN sites st ON st.id = u.site_id
        JOIN commissionings c ON c.unit_id = u.id
        WHERE NOT EXISTS (
            SELECT 1 FROM services s WHERE s.unit_id = u.id AND s.next_due IS NOT NULL
        )
        GROUP BY u.id
    """).fetchall()

    items = [dict(r) for r in from_services]
    for r in from_commissioning:
        item = dict(r)
        item["next_due"] = add_days(item.pop("last_commissioning"), MAINTENANCE_INTERVAL_DAYS)
        items.append(item)

    for item in sorted(items, key=lambda i: i["next_due"]):
        status, days_left = due_status(item["next_due"], today)
        item["days_left"] = days_left
        groups[status].append(item)

    groups["no_commissioning"] = db.execute("""
        SELECT u.id, u.brand, u.model, u.room, st.name AS site_name
        FROM units u
        JOIN sites st ON st.id = u.site_id
        WHERE NOT EXISTS (SELECT 1 FROM commissionings c WHERE c.unit_id = u.id)
        ORDER BY st.name, u.id
    """).fetchall()
    return groups


# ---------------------------------------------------------------- sites

@app.route("/")
def index():
    sites = get_db().execute("""
        SELECT s.*, COUNT(u.id) AS unit_count
        FROM sites s
        LEFT JOIN units u ON u.site_id = s.id
        GROUP BY s.id
        ORDER BY s.id DESC
    """).fetchall()
    return render_template("index.html", sites=sites, due=compute_due())


@app.route("/sites/new", methods=["GET", "POST"])
def site_new():
    if request.method == "POST":
        name = text("name")
        if not name:
            flash("O nome da obra é obrigatório.")
            return render_template("site_form.html"), 400
        db = get_db()
        cur = db.execute(
            "INSERT INTO sites (name, customer, address, phone, notes) VALUES (?, ?, ?, ?, ?)",
            (name, text("customer"), text("address"), text("phone"), text("notes")),
        )
        db.commit()
        return redirect(url_for("site_detail", site_id=cur.lastrowid))
    return render_template("site_form.html")


@app.route("/sites/<int:site_id>")
def site_detail(site_id):
    site = get_or_404("SELECT * FROM sites WHERE id = ?", (site_id,))
    units = get_db().execute("""
        SELECT u.*,
               EXISTS (SELECT 1 FROM installations i WHERE i.unit_id = u.id) AS has_install,
               EXISTS (SELECT 1 FROM commissionings c WHERE c.unit_id = u.id) AS has_commissioning
        FROM units u
        WHERE u.site_id = ?
        ORDER BY u.id
    """, (site_id,)).fetchall()
    return render_template("site_detail.html", site=site, units=units)


# ---------------------------------------------------------------- units

@app.route("/sites/<int:site_id>/units/new", methods=["GET", "POST"])
def unit_new(site_id):
    site = get_or_404("SELECT * FROM sites WHERE id = ?", (site_id,))
    if request.method == "POST":
        brand, model = text("brand"), text("model")
        if not brand or not model:
            flash("A marca e o modelo são obrigatórios.")
            return render_template("unit_form.html", site=site, unit_types=UNIT_TYPES), 400
        btu = num("btu")
        db = get_db()
        cur = db.execute(
            """INSERT INTO units (site_id, brand, model, unit_type, btu, refrigerant,
                                  serial_number, room, precharge_m, extra_gas_g_per_m)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (site_id, brand, model, text("unit_type"), int(btu) if btu is not None else None,
             text("refrigerant"), text("serial_number"), text("room"),
             num("precharge_m"), num("extra_gas_g_per_m")),
        )
        db.commit()
        return redirect(url_for("unit_detail", unit_id=cur.lastrowid))
    return render_template("unit_form.html", site=site, unit_types=UNIT_TYPES)


@app.route("/units/<int:unit_id>")
def unit_detail(unit_id):
    db = get_db()
    unit = get_or_404("""
        SELECT u.*, s.name AS site_name, s.customer
        FROM units u JOIN sites s ON s.id = u.site_id
        WHERE u.id = ?
    """, (unit_id,))
    installation = db.execute(
        "SELECT * FROM installations WHERE unit_id = ?", (unit_id,)).fetchone()
    ducts = db.execute("SELECT * FROM ducts WHERE unit_id = ? ORDER BY id", (unit_id,)).fetchall()
    outlets = db.execute("SELECT * FROM outlets WHERE unit_id = ? ORDER BY id", (unit_id,)).fetchall()
    commissionings = db.execute(
        "SELECT * FROM commissionings WHERE unit_id = ? ORDER BY date DESC, id DESC",
        (unit_id,)).fetchall()
    services = db.execute(
        "SELECT * FROM services WHERE unit_id = ? ORDER BY service_date DESC, id DESC",
        (unit_id,)).fetchall()
    return render_template(
        "unit_detail.html",
        unit=unit,
        installation=installation,
        ducts=ducts,
        outlets=outlets,
        commissionings=commissionings,
        services=services,
        duct_types=DUCT_TYPES,
        outlet_types=OUTLET_TYPES,
        today=date.today().isoformat(),
    )


@app.route("/units/<int:unit_id>/installation", methods=["POST"])
def installation_save(unit_id):
    get_or_404("SELECT id FROM units WHERE id = ?", (unit_id,))
    db = get_db()
    db.execute("""
        INSERT INTO installations (unit_id, install_date, pipe_length_m, pipe_liquid, pipe_gas,
                                   height_diff_m, power_cable, interconnect_cable, breaker,
                                   rcd, drain, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (unit_id) DO UPDATE SET
            install_date = excluded.install_date,
            pipe_length_m = excluded.pipe_length_m,
            pipe_liquid = excluded.pipe_liquid,
            pipe_gas = excluded.pipe_gas,
            height_diff_m = excluded.height_diff_m,
            power_cable = excluded.power_cable,
            interconnect_cable = excluded.interconnect_cable,
            breaker = excluded.breaker,
            rcd = excluded.rcd,
            drain = excluded.drain,
            notes = excluded.notes
    """, (unit_id, text("install_date"), num("pipe_length_m"), text("pipe_liquid"),
          text("pipe_gas"), num("height_diff_m"), text("power_cable"),
          text("interconnect_cable"), text("breaker"), text("rcd"), text("drain"),
          text("notes")))
    db.commit()
    flash("Instalação guardada.")
    return redirect(url_for("unit_detail", unit_id=unit_id) + "#instalacao")


@app.route("/units/<int:unit_id>/ducts", methods=["POST"])
def duct_add(unit_id):
    get_or_404("SELECT id FROM units WHERE id = ?", (unit_id,))
    db = get_db()
    db.execute(
        "INSERT INTO ducts (unit_id, duct_type, size, length_m, insulation_mm, notes) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (unit_id, text("duct_type"), text("size"), num("length_m"),
         num("insulation_mm"), text("notes")),
    )
    db.commit()
    return redirect(url_for("unit_detail", unit_id=unit_id) + "#condutas")


@app.route("/units/<int:unit_id>/outlets", methods=["POST"])
def outlet_add(unit_id):
    get_or_404("SELECT id FROM units WHERE id = ?", (unit_id,))
    name = text("name")
    if not name:
        flash("Indica o nome ou a divisão da grelha/difusor.")
        return redirect(url_for("unit_detail", unit_id=unit_id) + "#caudais")
    db = get_db()
    db.execute(
        "INSERT INTO outlets (unit_id, name, outlet_type, kind, airflow_m3h) VALUES (?, ?, ?, ?, ?)",
        (unit_id, name, text("outlet_type"), text("kind"), num("airflow_m3h")),
    )
    db.commit()
    return redirect(url_for("unit_detail", unit_id=unit_id) + "#caudais")


# Whitelist of tables that can be deleted from, so the URL can never
# be used to run SQL on any other table.
DELETABLE = {"ducts": "condutas", "outlets": "caudais", "services": "servicos"}


@app.route("/<table>/<int:item_id>/delete", methods=["POST"])
def item_delete(table, item_id):
    if table not in DELETABLE:
        abort(404)
    db = get_db()
    row = get_or_404(f"SELECT unit_id FROM {table} WHERE id = ?", (item_id,))
    db.execute(f"DELETE FROM {table} WHERE id = ?", (item_id,))
    db.commit()
    return redirect(url_for("unit_detail", unit_id=row["unit_id"]) + "#" + DELETABLE[table])


# ---------------------------------------------------------------- commissioning

@app.route("/units/<int:unit_id>/commissioning/new", methods=["GET", "POST"])
def commissioning_new(unit_id):
    db = get_db()
    unit = get_or_404("""
        SELECT u.*, s.name AS site_name
        FROM units u JOIN sites s ON s.id = u.site_id
        WHERE u.id = ?
    """, (unit_id,))
    installation = db.execute(
        "SELECT * FROM installations WHERE unit_id = ?", (unit_id,)).fetchone()

    if request.method == "POST":
        pipe_length = num("pipe_length_m")
        extra = num("extra_gas_g")
        if extra is None:
            extra = extra_gas(pipe_length, unit["precharge_m"], unit["extra_gas_g_per_m"])
        nitrogen_ok = {"1": 1, "0": 0}.get(request.form.get("nitrogen_ok", ""))

        cur = db.execute("""
            INSERT INTO commissionings (
                unit_id, date, technician, mode, nitrogen_bar, nitrogen_minutes, nitrogen_ok,
                vacuum_microns, vacuum_minutes, pipe_length_m, extra_gas_g,
                low_pressure_bar, high_pressure_bar, air_in_c, air_out_c,
                voltage_v, current_a, error_codes, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (unit_id, text("date") or date.today().isoformat(), text("technician"),
              text("mode"), num("nitrogen_bar"), num("nitrogen_minutes"), nitrogen_ok,
              num("vacuum_microns"), num("vacuum_minutes"), pipe_length, extra,
              num("low_pressure_bar"), num("high_pressure_bar"), num("air_in_c"),
              num("air_out_c"), num("voltage_v"), num("current_a"),
              text("error_codes"), text("notes")))
        db.commit()
        return redirect(url_for("commissioning_report", comm_id=cur.lastrowid))

    return render_template(
        "commissioning_form.html",
        unit=unit,
        installation=installation,
        today=date.today().isoformat(),
    )


@app.route("/commissioning/<int:comm_id>/report")
def commissioning_report(comm_id):
    db = get_db()
    c = get_or_404("SELECT * FROM commissionings WHERE id = ?", (comm_id,))
    unit = get_or_404("""
        SELECT u.*, s.name AS site_name, s.customer, s.address, s.phone
        FROM units u JOIN sites s ON s.id = u.site_id
        WHERE u.id = ?
    """, (c["unit_id"],))
    installation = db.execute(
        "SELECT * FROM installations WHERE unit_id = ?", (unit["id"],)).fetchone()
    ducts = db.execute("SELECT * FROM ducts WHERE unit_id = ? ORDER BY id", (unit["id"],)).fetchall()
    outlets = db.execute("SELECT * FROM outlets WHERE unit_id = ? ORDER BY id", (unit["id"],)).fetchall()

    supply_total = sum(o["airflow_m3h"] or 0 for o in outlets if o["kind"] == "Insuflação")
    return_total = sum(o["airflow_m3h"] or 0 for o in outlets if o["kind"] == "Retorno")
    vacuum_ok = None
    if c["vacuum_microns"] is not None:
        vacuum_ok = c["vacuum_microns"] <= VACUUM_TARGET_MICRONS

    return render_template(
        "report.html",
        c=c,
        unit=unit,
        installation=installation,
        ducts=ducts,
        outlets=outlets,
        supply_total=supply_total,
        return_total=return_total,
        dt=delta_t(c["air_in_c"], c["air_out_c"]),
        vacuum_ok=vacuum_ok,
        vacuum_target=VACUUM_TARGET_MICRONS,
    )


# ---------------------------------------------------------------- services

@app.route("/units/<int:unit_id>/services", methods=["POST"])
def service_add(unit_id):
    get_or_404("SELECT id FROM units WHERE id = ?", (unit_id,))
    service_type = text("service_type") or "Manutenção"
    service_date = text("service_date") or date.today().isoformat()
    next_due = text("next_due")
    if not next_due and service_type == "Manutenção":
        try:
            next_due = add_days(service_date, MAINTENANCE_INTERVAL_DAYS)
        except ValueError:
            flash("Data inválida.")
            return redirect(url_for("unit_detail", unit_id=unit_id) + "#servicos")

    db = get_db()
    db.execute(
        "INSERT INTO services (unit_id, service_type, service_date, work_done, error_code, "
        "parts, next_due) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (unit_id, service_type, service_date, text("work_done"), text("error_code"),
         text("parts"), next_due),
    )
    db.commit()
    return redirect(url_for("unit_detail", unit_id=unit_id) + "#servicos")


@app.route("/due")
def due():
    return render_template("due.html", due=compute_due())


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
