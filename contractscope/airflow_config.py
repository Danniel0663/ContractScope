"""Create the local Airflow auth file or emit its metadata DB connection."""
import json
import os
from pathlib import Path
import sys
from urllib.parse import quote


def main():
    if sys.argv[1] == "dsn":
        user = quote(os.environ["POSTGRES_USER"], safe="")
        password = quote(os.environ["POSTGRES_PASSWORD"], safe="")
        host = os.environ["CS_DB_HOST"]
        port = int(os.environ["CS_DB_PORT"])
        sys.stdout.write(f"postgresql+psycopg2://{user}:{password}@{host}:{port}/airflow_metadata")
    elif sys.argv[1] == "password-file":
        destination = Path(os.environ["AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_PASSWORDS_FILE"])
        destination.touch(mode=0o600, exist_ok=True)
        destination.write_text(json.dumps({"admin": os.environ["AIRFLOW_ADMIN_PASSWORD"]}), encoding="utf-8")
    else:
        raise SystemExit("Expected dsn or password-file.")


if __name__ == "__main__":
    main()
