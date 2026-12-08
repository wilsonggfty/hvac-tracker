# AVAC Tracker

A web app for managing HVAC jobs from start to finish: installation,
commissioning, ductwork and maintenance.

I work as an HVAC technician. On a typical job I run cable and pipework through
the building, install ducts and grilles, commission the units and come back later
for maintenance and repairs. All of that is usually recorded on paper, if at all.
I built this app to keep every job in one place and to produce a proper
commissioning report for the customer.

*(The interface is in Portuguese, because that is the language of my customers.)*

## Screenshots

**Commissioning report** (printable, or saved as a PDF from the browser)

![Commissioning report](screenshots/report.png)

**Unit page**: installation, ducts, airflow, commissioning and service history

![Unit page](screenshots/unit.png)

**Dashboard**

![Dashboard](screenshots/dashboard.png)

## Features

- **Sites (obras)** with customer details, each holding many units
- **Units** of any type: wall split, ducted, cassette, multi-split, VRF
- **Installation record**: pipe sizes and length, height difference, power and
  interconnect cables, breaker, RCD, condensate drain
- **Ductwork**: duct type, size, length and insulation
- **Grilles and diffusers** with measured airflow and supply/return totals
- **Commissioning sheet**: nitrogen pressure test, vacuum, working pressures,
  supply/return air temperatures, voltage and current
- **Automatic extra refrigerant calculation** from pipe length, pre-charge
  length and grams per metre, live in the form and saved on the report
- **Printable commissioning report** with signature lines
- **Maintenance and repairs** with error codes and parts replaced
- **Maintenance dashboard**: overdue, due this week, later, and units without
  commissioning. The first maintenance is due 6 months after commissioning.

## Tech stack

- Python 3, Flask
- SQLite with 7 related tables, foreign keys and cascading deletes
- Jinja2 templates with inheritance and macros
- Plain CSS (works on a phone on site) and a little JavaScript
- pytest: 17 automated tests

## Technical points

- **Business rules are kept separate** in `calc.py` (extra gas, ΔT, due dates),
  so they can be unit tested without a web server.
- **SQL**: JOINs, a correlated subquery to find each unit's latest service,
  `NOT EXISTS` for units without commissioning, and an UPSERT
  (`ON CONFLICT ... DO UPDATE`) so installation data can be edited.
- **Security**: all SQL uses parameters (no SQL injection), templates escape
  output (no XSS), and the delete route only accepts a whitelist of tables.
- **Forms accept Portuguese decimals** like `2,5` as well as `2.5`.
- **Post/Redirect/Get** after every form, so refreshing never saves twice.

## How to run

    git clone https://github.com/wilsonggfty/hvac-tracker.git
    cd hvac-tracker
    python -m venv venv
    venv\Scripts\activate          (Mac/Linux: source venv/bin/activate)
    pip install -r requirements.txt
    python app.py

Then open http://127.0.0.1:5000

Run the tests with:

    pytest

## Company branding

The app name and company logo are set in `instance/config.py`, which is not
committed to Git (see `config.example.py`). This keeps private branding out of
the public repository: on GitHub the app is "AVAC Tracker", while a company can
run it locally with its own name and logo on the commissioning reports.

## Planned

- Edit and delete sites and units
- User login for several technicians
- Photos of the installation
- Java / Spring Boot version of the backend
