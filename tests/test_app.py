"""The real Azure SDK against Azurite, Microsoft's storage emulator."""
import os
import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

# Public test account of the emulator, the same for everyone.
os.environ.setdefault(
    "AZURE_STORAGE_CONNECTION_STRING",
    "DefaultEndpointsProtocol=http;AccountName=devstoreaccount1;"
    "AccountKey=Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw==;"
    "BlobEndpoint=http://127.0.0.1:10000/devstoreaccount1;"
    "QueueEndpoint=http://127.0.0.1:10001/devstoreaccount1;",
)

from app import storage, worker
from app.api import app


@pytest.fixture
def client():
    with TestClient(app) as client:
        for name in (storage.JOBS, storage.FAILED_JOBS):
            storage.queue(name).clear_messages()
        yield client


def upload(client, text):
    response = client.post("/files", files={"file": ("expenses.csv", text.encode())})
    assert response.status_code == 202
    return response.json()["result"]


def test_a_file_is_processed_in_the_background(client):
    url = upload(client, "category,amount\nmeals,10.10\ntravel,5\nmeals,0.20\n")
    assert client.get(url).status_code == 404  # not ready yet
    assert worker.run_once() is True
    assert client.get(url).json() == {
        "status": "done",
        "totals": {"meals": "10.30", "travel": "5"},
        "invalid_lines": [],
    }
    assert worker.run_once() is False  # the message is gone


def test_invalid_lines_are_reported(client):
    url = upload(client, "category,amount\nmeals,abc\n,4\nmeals,NaN\nmeals,2\nmeals\n")
    worker.run_once()
    assert client.get(url).json()["invalid_lines"] == [2, 3, 4, 6]
    assert client.get(url).json()["totals"] == {"meals": "2"}


def test_a_file_without_the_right_columns_is_rejected(client):
    url = upload(client, "a,b\n1,2\n")
    worker.run_once()
    assert client.get(url).json()["status"] == "rejected"


def test_a_job_that_keeps_failing_is_put_aside(client):
    job = str(uuid4())  # no file behind this job
    storage.queue(storage.JOBS).send_message(job)
    for _ in range(3):
        assert worker.run_once(hide_for=1) is True
        time.sleep(1.5)
    assert worker.run_once() is False
    assert storage.queue(storage.FAILED_JOBS).receive_message().content == job
