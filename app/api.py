"""Accepts a file, answers at once, and lets a worker do the job."""
import json
import os
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

from azure.core.exceptions import ResourceNotFoundError
from fastapi import FastAPI, HTTPException, UploadFile

from . import storage

MAX_BYTES = 5 * 1024 * 1024


@asynccontextmanager
async def lifespan(_: FastAPI):
    if not os.environ.get("AZURE_STORAGE_ACCOUNT"):
        storage.create_local_resources()
    yield


app = FastAPI(title="Azure File Processor", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/files", status_code=202)
def upload(file: UploadFile):
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "The file is larger than 5 MB")
    job = str(uuid4())
    # The file first, the message second: the worker never looks for a missing file.
    storage.container(storage.INBOX).upload_blob(f"{job}.csv", data)
    storage.queue(storage.JOBS).send_message(job)
    return {"id": job, "result": f"/files/{job}"}


@app.get("/files/{job}")
def result(job: UUID):
    try:
        blob = storage.container(storage.RESULTS).download_blob(f"{job}.json")
    except ResourceNotFoundError:
        raise HTTPException(404, "No result yet. Try again in a few seconds.") from None
    return json.loads(blob.readall())
