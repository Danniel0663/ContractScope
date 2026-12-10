"""Generate the local, ignored Compose credentials once."""
import os
from pathlib import Path
import secrets


def main():
    root = Path(__file__).resolve().parents[1]
    output = root / ".env"
    values = {"POSTGRES_PASSWORD": secrets.token_hex(24), "AIRFLOW_ADMIN_PASSWORD": secrets.token_hex(18),
              "AIRFLOW_JWT_SECRET": secrets.token_hex(32)}
    lines = (root / ".env.example").read_text(encoding="utf-8").splitlines()
    try:
        fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        print("Using the existing .env.")
        return
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        for line in lines:
            key, _, _ = line.partition("=")
            file.write(f"{key}={values[key]}\n" if key in values else line + "\n")
    print("Created the local .env file.")


if __name__ == "__main__":
    main()
