# StatusFunction

Provides a fast API endpoint for polling the status and result of an advertisement generation job. The Flutter client calls this endpoint periodically until the job completes or fails.

## Endpoint

```
GET /status/{jobId}
```

## Behaviour

1. Extracts `jobId` from the URL path parameters.
2. Fetches the job item from the DynamoDB Jobs table.
3. Returns the full job record, including status, timestamps, and result URLs.
4. Uses a custom `DecimalEncoder` to serialise DynamoDB `Decimal` types to JSON-compatible integers and floats.

## Responses

**Pending:**
```json
{
  "jobId": "...",
  "status": "PENDING",
  "createdAt": 1700000000
}
```

**Complete:**
```json
{
  "jobId": "...",
  "status": "COMPLETE",
  "finalVideoUrl": "https://..."
}
```

**Failed:**
```json
{
  "jobId": "...",
  "status": "FAILED",
  "errorMessage": "..."
}
```

**Not Found (404):**
```json
{
  "message": "Job not found."
}
```

## Configuration

| Environment Variable | Description |
|---------------------|-------------|
| `JOBS_TABLE_NAME` | DynamoDB table for job tracking (set by SAM template) |

## IAM Permissions

- DynamoDB read access on the Jobs table
