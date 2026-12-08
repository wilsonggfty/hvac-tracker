-- AVAC Tracker database schema
-- One site (obra) has many units; each unit has installation data,
-- ducts, outlets (grilles/diffusers), commissionings and services.

CREATE TABLE IF NOT EXISTS sites (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    customer    TEXT,
    address     TEXT,
    phone       TEXT,
    notes       TEXT,
    created_at  TEXT DEFAULT (date('now'))
);

CREATE TABLE IF NOT EXISTS units (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id            INTEGER NOT NULL REFERENCES sites (id) ON DELETE CASCADE,
    brand              TEXT NOT NULL,
    model              TEXT NOT NULL,
    unit_type          TEXT,
    btu                INTEGER,
    refrigerant        TEXT,
    serial_number      TEXT,
    room               TEXT,
    precharge_m        REAL,   -- pipe length covered by factory charge
    extra_gas_g_per_m  REAL    -- extra refrigerant per metre above pre-charge
);

CREATE TABLE IF NOT EXISTS installations (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id             INTEGER NOT NULL UNIQUE REFERENCES units (id) ON DELETE CASCADE,
    install_date        TEXT,
    pipe_length_m       REAL,
    pipe_liquid         TEXT,
    pipe_gas            TEXT,
    height_diff_m       REAL,
    power_cable         TEXT,
    interconnect_cable  TEXT,
    breaker             TEXT,
    rcd                 TEXT,
    drain               TEXT,
    notes               TEXT
);

CREATE TABLE IF NOT EXISTS ducts (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id        INTEGER NOT NULL REFERENCES units (id) ON DELETE CASCADE,
    duct_type      TEXT,
    size           TEXT,
    length_m       REAL,
    insulation_mm  REAL,
    notes          TEXT
);

CREATE TABLE IF NOT EXISTS outlets (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id      INTEGER NOT NULL REFERENCES units (id) ON DELETE CASCADE,
    name         TEXT NOT NULL,
    outlet_type  TEXT,
    kind         TEXT,          -- 'Insuflação' or 'Retorno'
    airflow_m3h  REAL
);

CREATE TABLE IF NOT EXISTS commissionings (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id            INTEGER NOT NULL REFERENCES units (id) ON DELETE CASCADE,
    date               TEXT NOT NULL,
    technician         TEXT,
    mode               TEXT,
    nitrogen_bar       REAL,
    nitrogen_minutes   REAL,
    nitrogen_ok        INTEGER,  -- 1 = passed, 0 = failed, NULL = not recorded
    vacuum_microns     REAL,
    vacuum_minutes     REAL,
    pipe_length_m      REAL,
    extra_gas_g        REAL,
    low_pressure_bar   REAL,
    high_pressure_bar  REAL,
    air_in_c           REAL,
    air_out_c          REAL,
    voltage_v          REAL,
    current_a          REAL,
    error_codes        TEXT,
    notes              TEXT
);

CREATE TABLE IF NOT EXISTS services (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id       INTEGER NOT NULL REFERENCES units (id) ON DELETE CASCADE,
    service_type  TEXT NOT NULL,   -- 'Manutenção' or 'Reparação'
    service_date  TEXT NOT NULL,
    work_done     TEXT,
    error_code    TEXT,
    parts         TEXT,
    next_due      TEXT
);
