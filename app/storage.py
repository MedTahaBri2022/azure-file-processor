"""Azure Blob Storage and Queue Storage clients.

On Azure: AZURE_STORAGE_ACCOUNT is set and the managed identity signs in, no key anywhere.
On a laptop: AZURE_STORAGE_CONNECTION_STRING points to the Azurite emulator.
"""
import os
from functools import lru_cache

from azure.core.exceptions import ResourceExistsError
from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient, ContainerClient
from azure.storage.queue import QueueClient

INBOX, RESULTS = "inbox", "results"
JOBS, FAILED_JOBS = "jobs", "jobs-failed"


@lru_cache
def container(name: str) -> ContainerClient:
    account = os.environ.get("AZURE_STORAGE_ACCOUNT")
    if account:
        service = BlobServiceClient(f"https://{account}.blob.core.windows.net", DefaultAzureCredential())
    else:
        service = BlobServiceClient.from_connection_string(os.environ["AZURE_STORAGE_CONNECTION_STRING"])
    return service.get_container_client(name)


@lru_cache
def queue(name: str) -> QueueClient:
    account = os.environ.get("AZURE_STORAGE_ACCOUNT")
    if account:
        return QueueClient(f"https://{account}.queue.core.windows.net", name, credential=DefaultAzureCredential())
    return QueueClient.from_connection_string(os.environ["AZURE_STORAGE_CONNECTION_STRING"], name)


def create_local_resources() -> None:
    """Only for the emulator: on Azure, Terraform creates them."""
    for resource in (container(INBOX), container(RESULTS)):
        try:
            resource.create_container()
        except ResourceExistsError:
            pass
    for name in (JOBS, FAILED_JOBS):
        try:
            queue(name).create_queue()
        except ResourceExistsError:
            pass
