# Azure File Processor

Send a CSV file of expenses: the API answers at once, and a worker computes the
totals per category in the background.

**Python · FastAPI · Azure Blob Storage · Azure Queue Storage · Azure Container Apps · Terraform · Docker · pytest**

```
POST /files ──► API ──► Blob Storage (inbox) + message in Queue Storage
                                                     │
GET /files/{id} ◄── Blob Storage (results) ◄── worker ┘
```

## Design

- **No password or key on Azure.** The two containers sign in with a managed
  identity, and the storage account refuses keys.
- **A failed job is tried three times**, then put aside in the `jobs-failed` queue.
- **A job received twice** writes the same result again, without an error.
- Only the API can be reached from the internet, not the worker.

## Run it locally

Azurite, Microsoft's emulator, replaces Azure. No account is needed.

```bash
docker compose up --build
printf 'category,amount\nmeals,10.10\ntravel,5\n' > expenses.csv
curl -F file=@expenses.csv localhost:8000/files
curl localhost:8000/files/<id>
```

## Deploy on Azure

This creates resources that can cost money: check the prices first, and run
`terraform destroy` when you have finished.

```bash
az login
export ARM_SUBSCRIPTION_ID=<your subscription>
docker build -t ghcr.io/<you>/azure-file-processor:1 . && docker push ghcr.io/<you>/azure-file-processor:1
cd terraform && terraform init
terraform apply -var image=ghcr.io/<you>/azure-file-processor:1 -var name=<a unique name>
```

The image must be public. API documentation: `<api_url>/docs`.

## What was verified

| Part | How |
| --- | --- |
| API and worker | 4 tests with the real Azure SDK on Azurite |
| Docker stack | started in CI, a file goes through it |
| Terraform | `validate`, and 3 tests with a mocked provider |
| Deployment on a real Azure account | **not done yet** |

## Limits

- No sign-in on the API: add one before any real use.
- Old files are never deleted.

## License

MIT
