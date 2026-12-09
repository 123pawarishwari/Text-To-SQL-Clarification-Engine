"""Create the database, tables, sample data and the read-only user.

    python -m scripts.setup_database            first-time setup
    python -m scripts.setup_database --reset    delete the 5 project tables and rebuild
"""
import argparse
import sys
from datetime import date

import psycopg
from psycopg import sql
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.config import get_settings
from app.database import seed
from app.database.models import ALLOWED_TABLES, Base


def setup(admin_url: str, app_url: str, reset: bool = False, end: date | None = None) -> dict:
    admin, app = make_url(admin_url), make_url(app_url)
    if not app.username or not app.password or not app.database:
        raise SystemExit("DATABASE_URL needs a user, password and database name.")
    if app.username == admin.username:
        raise SystemExit("DATABASE_URL must use a different (read-only) user than the admin.")

    conninfo = dict(host=admin.host, port=admin.port, user=admin.username,
                    password=admin.password, dbname=admin.database)
    # 1. Database and read-only role. psycopg.sql safely quotes names and passwords.
    with psycopg.connect(**conninfo, autocommit=True) as conn:
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", [app.database]).fetchone():
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(app.database)))
        role = conn.execute("SELECT rolsuper FROM pg_roles WHERE rolname = %s", [app.username]).fetchone()
        if role and role[0]:
            raise SystemExit(f"{app.username} is a superuser; choose another name.")
        verb = sql.SQL("ALTER" if role else "CREATE")
        conn.execute(sql.SQL("{} ROLE {} LOGIN PASSWORD {}").format(
            verb, sql.Identifier(app.username), sql.Literal(app.password)))

    # 2. Tables and data.
    engine = create_engine(admin.set(database=app.database))
    if reset:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with engine.connect() as conn:
        has_data = conn.execute(text("SELECT EXISTS (SELECT 1 FROM customers)")).scalar()
    if not has_data:
        seed.load(engine, seed.generate(end or date.today()))

    # 3. Permissions: SELECT on the project tables and nothing else.
    user = '"' + app.username.replace('"', '""') + '"'
    with engine.begin() as conn:
        conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {user}"))
        conn.execute(text(f"GRANT SELECT ON {', '.join(ALLOWED_TABLES)} TO {user}"))
    with engine.connect() as conn:
        counts = {t: conn.execute(text(f"SELECT count(*) FROM {t}")).scalar() for t in ALLOWED_TABLES}
    engine.dispose()
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("--end-date", type=date.fromisoformat, help="last day of sample data")
    args = parser.parse_args()
    s = get_settings()
    if not s.database_admin_url.get_secret_value() or not s.database_url.get_secret_value():
        sys.exit("Set DATABASE_ADMIN_URL and DATABASE_URL in .env first.")
    result = setup(s.database_admin_url.get_secret_value(), s.database_url.get_secret_value(),
                   args.reset, args.end_date)
    print("Database ready. Row counts:", result)
