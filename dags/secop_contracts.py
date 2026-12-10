"""Daily SECOP II snapshot refresh and post-load reconciliation."""
from datetime import date, timedelta
import os

from airflow.sdk import dag, task
import pendulum


@dag(
    dag_id="secop_contracts", schedule="0 6 * * *",
    start_date=pendulum.datetime(2026, 7, 1, tz="America/Bogota"),
    catchup=False, max_active_runs=1, tags=["secop-ii", "contractscope"],
    default_args={"retries": 2, "retry_delay": timedelta(minutes=2)},
)
def secop_contracts():
    @task(execution_timeout=timedelta(minutes=35))
    def refresh_snapshot():
        from contractscope.etl import ingest

        return ingest(date.fromisoformat(os.environ["CS_START"]), date.fromisoformat(os.environ["CS_END"]))

    @task
    def reconcile(result):
        from contractscope.etl import verify_snapshot

        snapshot = verify_snapshot(result["snapshot_sha256"])
        print(f"Verified {snapshot['verified_rows']:,} contracts. SHA-256: {snapshot['snapshot_sha256']}")

    reconcile(refresh_snapshot())


secop_contracts()
