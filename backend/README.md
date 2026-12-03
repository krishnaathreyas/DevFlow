# AdForge — Backend (AWS Serverless)

The backend is a serverless application deployed on AWS using the Serverless Application Model (SAM). It provides REST API endpoints for advertisement URL retrieval, AI-assisted ad generation, and job status tracking.

---

## Architecture Overview

```mermaid
flowchart TD
    APIGW["API Gateway"]

    subgraph Lambdas["Lambda Functions"]
        AVF["AdVideoFunction\n(GET /products/{id}/advertisement)"]
        FF["ForgeFunction\n(POST /forge)"]
        SF["StatusFunction\n(GET /status/{jobId})"]
        WF["WorkerFunction\n(async pipeline)"]
        ATF["AudioTestFunction\n(audio-only test)"]
    end

    subgraph Storage["Data & Storage"]
        DDB["DynamoDB\nJobsTable"]
        CC["DynamoDB\nClipCacheTable"]
        S3["S3 Bucket\n(adforge)"]
        SSM["SSM Parameter\nStore"]
    end

    APIGW --> AVF
    APIGW --> FF
    APIGW --> SF
    AVF --> S3
    FF --> DDB
    FF -->|"async invoke"| WF
    SF --> DDB
    WF --> DDB
    WF --> S3
    WF --> SSM
    WF --> CC
```

The backend serves two distinct workflows:

1. **Advertisement URL delivery (production):** `AdVideoFunction` looks up a product's S3 key and returns a presigned URL. This is the active production endpoint used by the QR scanning flow.

2. **AI-assisted generation (experimental):** `ForgeFunction` → `WorkerFunction` pipeline that generates advertisements using LLM, TTS, and video assembly services. This pipeline is fully implemented but not invoked by the current production QR flow.

---

## Lambda Functions

### AdVideoFunction

- **Path:** `GET /products/{productId}/advertisement`
- **Timeout:** 10 seconds
- **Purpose:** Returns a presigned S3 URL for a product's pre-uploaded advertisement video.
- **Logic:**
  1. Extract `productId` from path parameters.
  2. Look up the product in `PRODUCT_AD_MAP`.
  3. Generate a presigned S3 URL with 1-hour expiry.
  4. Return the URL with product metadata.
- **Dependencies:** `boto3` (AWS SDK)
- **IAM:** S3 read access to `adforge` bucket

### ForgeFunction

- **Path:** `POST /forge`
- **Timeout:** 29 seconds
- **Purpose:** Accepts an ad generation request, creates a DynamoDB job entry, and asynchronously invokes the Worker Lambda.
- **Logic:**
  1. Parse the request body (`sku`, `user_context`).
  2. Generate a UUID job ID.
  3. Write a `PENDING` entry to the Jobs table.
  4. Invoke `WorkerFunction` asynchronously (`InvocationType: Event`).
  5. Return the job ID immediately (202 Accepted).
- **Dependencies:** `boto3`

### StatusFunction

- **Path:** `GET /status/{jobId}`
- **Timeout:** 29 seconds
- **Purpose:** Returns the current status of a generation job from DynamoDB.
- **Logic:**
  1. Fetch the job item by `jobId`.
  2. Return the full item with a custom `DecimalEncoder` for DynamoDB numeric types.
- **Responses:** `PENDING`, `COMPLETE` (with `finalVideoUrl`), or `FAILED` (with `errorMessage`).

### WorkerFunction (Experimental)

- **Timeout:** 900 seconds (15 minutes)
- **Memory:** 1024 MB
- **Purpose:** Executes the full AI advertisement generation pipeline.
- **Pipeline stages:**
  1. Load product metadata from `product_db.json` in S3.
  2. Generate a creative blueprint via OpenRouter (Gemini Flash).
  3. Generate voiceover via ElevenLabs TTS.
  4. Generate video clips via Hugging Face Spaces (Gradio client).
  5. Assemble final video via Shotstack.
  6. Update DynamoDB with the final video URL or error.
- **API keys:** Retrieved from SSM Parameter Store at runtime.

### AudioTestFunction

- **Path:** `POST /forge-audio-test`
- **Timeout:** 120 seconds
- **Purpose:** Runs only the blueprint and voiceover stages (no video generation). Used for testing the LLM and TTS integrations independently.

---

## AWS Resources

Defined in `template.yaml`:

| Resource | Type | Configuration |
|----------|------|--------------|
| `JobsTable` | DynamoDB | Partition key: `jobId` (String), on-demand billing |
| `ClipCacheTable` | DynamoDB | Partition key: `promptHash` (String), on-demand billing |
| `adforge` | S3 Bucket | Private, stores ads, clips, audio, product shots |

---

## Directory Structure

```
backend/
├── template.yaml              # SAM infrastructure definition
├── samconfig.toml             # Deployment configuration
├── product_db.json            # Product metadata and S3 key mapping
├── ad_video_function/         # Presigned URL Lambda
│   ├── app.py
│   ├── requirements.txt
│   └── README.md
├── forge_function/            # Job creation Lambda
│   ├── app.py
│   ├── requirements.txt
│   └── README.md
├── worker_function/           # AI pipeline Lambda
│   ├── app.py
│   ├── requirements.txt
│   └── README.md
└── status_function/           # Job status Lambda
    ├── app.py
    ├── requirements.txt
    └── README.md
```

---

## API Reference

### GET `/products/{productId}/advertisement`

**Request:**
```
GET /products/PROD-S24ULTRA/advertisement
```

**200 OK:**
```json
{
  "videoUrl": "https://adforge.s3.ap-south-1.amazonaws.com/ads/s24.mp4?X-Amz-Algorithm=...",
  "productName": "Galaxy S24 Ultra",
  "productId": "PROD-S24ULTRA"
}
```

**404 Not Found:**
```json
{
  "error": "Product not found",
  "productId": "UNKNOWN-ID"
}
```

### POST `/forge`

**Request:**
```json
{
  "sku": "PROD-S24ULTRA",
  "user_context": "A festive season ad targeting young professionals"
}
```

**202 Accepted:**
```json
{
  "jobId": "a1b2c3d4-e5f6-7890-1234-567890abcdef",
  "status": "PROCESSING"
}
```

### GET `/status/{jobId}`

**200 OK (pending):**
```json
{ "status": "PENDING" }
```

**200 OK (complete):**
```json
{
  "status": "COMPLETE",
  "finalVideoUrl": "https://..."
}
```

**200 OK (failed):**
```json
{
  "status": "FAILED",
  "errorMessage": "..."
}
```

---

## Configuration

### SSM Parameter Store

API keys must be stored before deployment:

| Parameter | Description |
|-----------|-------------|
| `/ad-forge/openrouter-api-key` | OpenRouter API key |
| `/ad-forge/elevenlabs-api-key` | ElevenLabs API key |
| `/ad-forge/hf-token` | Hugging Face access token |
| `/ad-forge/shotstack-api-key` | Shotstack API key |

```bash
aws ssm put-parameter \
  --name "/ad-forge/openrouter-api-key" \
  --value "YOUR_KEY" \
  --type SecureString \
  --profile adforge-new
```

> **Note:** `AdVideoFunction` does not require any external API keys.

### Environment Variables

Configured automatically by SAM via `template.yaml`. Key variables:

| Variable | Function | Value |
|----------|----------|-------|
| `AD_VIDEO_BUCKET` | AdVideoFunction | `adforge` |
| `PRESIGN_EXPIRY_SECONDS` | AdVideoFunction | `3600` |
| `JOBS_TABLE_NAME` | ForgeFunction, Worker, Status | DynamoDB table ref |
| `PRODUCT_DB_BUCKET` | WorkerFunction | `adforge` |

---

## Deployment

### Prerequisites

- AWS CLI v2 with a configured profile
- AWS SAM CLI
- Python 3.11
- Docker (for `sam build`)

### Commands

```bash
cd backend/

# Validate the template
sam validate

# Build all Lambda functions
sam build

# Deploy (first time)
sam deploy --guided --profile adforge-new

# Deploy (subsequent)
sam deploy --profile adforge-new
```

### Deployment Configuration

Stored in `samconfig.toml`:

| Setting | Value |
|---------|-------|
| Stack name | `adforge-academia` |
| Region | `ap-south-1` |
| Profile | `adforge-new` |
| Confirm changeset | `true` |

---

## Product Metadata

`product_db.json` maps product identifiers to metadata and S3 keys:

```json
{
  "PROD-S24ULTRA": {
    "productName": "Galaxy S24 Ultra",
    "product_shot_url": ["s3://adforge/curated_clips/s24_camera_shot.mp4"],
    "ad_s3_key": "ads/s24.mp4"
  }
}
```

The `ad_s3_key` field is used by `AdVideoFunction` to generate presigned URLs. The `product_shot_url` field is used by the experimental Worker pipeline for brand-safe product shots.
