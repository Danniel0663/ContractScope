"""Trigger the real Airflow DAG, wait for success and verify API readiness."""
from argparse import ArgumentParser
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]


def settings():
    return {
        **{key: value for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines()
           if line.strip() and not line.startswith("#") and "=" in line
           for key, value in [line.split("=", 1)]},
        **os.environ,
    }


def request(url, *, method="GET", payload=None, token=None):
    headers = {"Accept": "application/json"}
    encoded = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        encoded = json.dumps(payload).encode()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urlopen(Request(url, data=encoded, headers=headers, method=method), timeout=12) as response:
        return json.load(response)


def until(load, deadline, label):
    while monotonic() < deadline:
        try:
            value = load()
            if value:
                return value
        except HTTPError as error:
            if error.code not in (404, 502, 503, 504):
                raise RuntimeError(f"{label} returned HTTP {error.code}.") from None
        except (ConnectionError, TimeoutError, URLError):
            pass
        sleep(4)
    raise TimeoutError(f"{label} did not complete within the configured timeout.")


def run(timeout):
    config = settings()
    airflow = f"http://127.0.0.1:{config.get('CS_AIRFLOW_PORT', '8082')}"
    api = f"http://127.0.0.1:{config.get('CS_API_PORT', '8001')}"
    deadline = monotonic() + timeout
    auth = until(lambda: request(airflow + "/auth/token", method="POST", payload={
        "username": "admin", "password": config["AIRFLOW_ADMIN_PASSWORD"],
    }), deadline, "Airflow authentication")
    token = auth["access_token"]
    dag = airflow + "/api/v2/dags/secop_contracts"
    until(lambda: request(dag, token=token), deadline, "SECOP DAG discovery")
    request(dag + "?update_mask=is_paused", method="PATCH", token=token, payload={"is_paused": False})
    run_id = f"manual__contractscope_{uuid4().hex[:12]}"
    request(dag + "/dagRuns", method="POST", token=token, payload={
        "dag_run_id": run_id, "logical_date": datetime.now(timezone.utc).isoformat(),
    })
    print(f"Triggered {run_id}.", flush=True)

    def status():
        value = request(f"{dag}/dagRuns/{run_id}", token=token)
        state = value["state"]
        if state == "failed":
            raise RuntimeError(f"{run_id} failed. See the Airflow task logs.")
        return value if state == "success" else None

    until(status, deadline, "SECOP DAG run")
    until(lambda: request(api + "/ready")["status"] == "ready", deadline, "ContractScope API readiness")
    print(json.dumps({"airflow_run": run_id, **request(api + "/v1/snapshot")}, ensure_ascii=False))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--timeout", type=int, default=1200)
    args = parser.parse_args()
    run(args.timeout)
