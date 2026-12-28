"""Reads jobs from the queue: totals each CSV file per category and saves the result."""
import csv
import io
import json
import logging
import time
from collections import defaultdict
from decimal import Decimal, InvalidOperation

from . import storage

MAX_ATTEMPTS = 3
log = logging.getLogger("worker")


def summarize(data: bytes) -> dict:
    """Totals per category. Invalid lines are reported, not silently lost."""
    try:
        reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
    except UnicodeDecodeError:
        return {"status": "rejected", "reason": "The file is not UTF-8 text"}
    if not {"category", "amount"} <= set(reader.fieldnames or []):
        return {"status": "rejected", "reason": "The columns category and amount are required"}
    totals: dict[str, Decimal] = defaultdict(Decimal)
    errors = []
    for row in reader:
        try:
            amount = Decimal(row["amount"])
            if not amount.is_finite() or not row["category"]:
                raise ValueError
            totals[row["category"]] += amount
        except (InvalidOperation, ValueError, TypeError):
            errors.append(reader.line_num)
    return {
        "status": "done",
        "totals": {category: str(total) for category, total in sorted(totals.items())},
        "invalid_lines": errors,
    }


def process(job: str) -> None:
    data = storage.container(storage.INBOX).download_blob(f"{job}.csv").readall()
    # overwrite: a job delivered twice gives the same result, not an error.
    storage.container(storage.RESULTS).upload_blob(f"{job}.json", json.dumps(summarize(data)), overwrite=True)


def run_once(hide_for: int = 60) -> bool:
    """Handles one message. A failed message comes back after `hide_for` seconds."""
    jobs = storage.queue(storage.JOBS)
    message = jobs.receive_message(visibility_timeout=hide_for)
    if message is None:
        return False
    try:
        process(message.content)
    except Exception:
        log.exception("Job %s failed, attempt %s", message.content, message.dequeue_count)
        if message.dequeue_count < MAX_ATTEMPTS:
            return True
        storage.queue(storage.FAILED_JOBS).send_message(message.content)
    jobs.delete_message(message)
    return True


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("azure").setLevel(logging.WARNING)
    while True:
        try:
            if not run_once():
                time.sleep(2)
        except Exception:  # storage unreachable: wait and try again
            log.exception("Queue not available")
            time.sleep(10)
