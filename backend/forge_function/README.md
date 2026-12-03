# ForgeFunction

Acts as the fast, synchronous API endpoint for starting advertisement generation jobs. It validates incoming requests, creates a job record in DynamoDB, and asynchronously invokes the long-running Worker Lambda.

## Endpoint

```
POST /forge
```

## Behaviour

1. Parses the request body for `sku` and `user_context`.
2. Generates a UUID job identifier.
3. Writes a `PENDING` job entry to the DynamoDB Jobs table with the request data and timestamp.
4. Invokes the `WorkerFunction` asynchronously (`InvocationType: Event`) with the job ID as payload.
5. Returns the job ID immediately with HTTP 202 Accepted.

This function is designed to respond within 2 seconds, offloading all heavy processing to the Worker Lambda.

## Request

```json
{
  "sku": "PROD-S24ULTRA",
  "user_context": "A festive season ad targeting young professionals"
}
```

## Response (202 Accepted)

```json
{
  "jobId": "a1b2c3d4-e5f6-7890-1234-567890abcdef",
  "status": "PROCESSING"
}
```

## Configuration

| Environment Variable | Description |
|---------------------|-------------|
| `JOBS_TABLE_NAME` | DynamoDB table for job tracking (set by SAM template) |
| `WORKER_FUNCTION_NAME` | Lambda function ARN to invoke asynchronously (set by SAM template) |

## IAM Permissions

- DynamoDB CRUD on the Jobs table
- Lambda invoke on the Worker function
