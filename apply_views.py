from pathlib import Path

from sqlalchemy import text

from connect_db import get_db

# functions/ first, since views call them (e.g. du_per_acre). Some functions also
# read from views (du_density reads vw_waltham_parcel_units_*), so function bodies
# aren't validated at creation time; references are resolved when they're called.
FUNCTIONS_DIR = Path(__file__).parent / "functions"
VIEWS_DIR = Path(__file__).parent / "views"

con = get_db()

for sql_dir in (FUNCTIONS_DIR, VIEWS_DIR):
    for path in sorted(sql_dir.glob("*.sql")):
        with con.begin() as conn:
            conn.execute(text("SET LOCAL check_function_bodies = off"))
            conn.execute(text(path.read_text()))
        print(f"Applied {sql_dir.name}/{path.name}")
