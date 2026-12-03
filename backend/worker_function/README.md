# WorkerFunction

The long-running asynchronous Lambda that executes the multi-stage AI advertisement generation pipeline. It is invoked asynchronously by the ForgeFunction and updates the DynamoDB Jobs table with progress and results.

> **Note:** This function implements the experimental AI generation pipeline. The current production workflow uses pre-uploaded advertisements delivered via `AdVideoFunction` and does not invoke this function. The implementation remains available for demonstration and future use.

## Pipeline Stages

### Stage 1: Product Metadata Loading

- Reads `product_db.json` from the S3 bucket to retrieve product names, curated product shot URLs, and advertisement S3 keys.

### Stage 2: Creative Blueprint Generation

- **Service:** OpenRouter API (Google Gemini Flash)
- Sends product details and user marketing context to the LLM.
- Receives a structured JSON blueprint containing scene descriptions, a voiceover script, and voice selection.

### Stage 3: Voiceover Synthesis

- **Service:** ElevenLabs Text-to-Speech API
- **Model:** `eleven_flash_v2_5`
- **Available voices:**
  - Liam (`TX3LPaxmHKxFdv7VOQHJ`), Eric (`cjVigY5qzO86Huf0OWal`)
  - Bella (`hpp4J3VqNfWAUOO0d1Us`), Jessica (`cgSgspJ2msm6clMCkdW9`)
- Generates an MP3 voiceover from the blueprint's script.
- Uploads the audio to the `audio/` prefix in S3.

### Stage 4: Video Clip Generation

- **Service:** Hugging Face Spaces (Lightricks/LTX-2.5) via `gradio_client`
- Generates individual video clips from scene descriptions.
- **Parameters:** 5.0s duration, 768×512 resolution
- Checks the `ClipCacheTable` to avoid regenerating identical clips.
- Uploads clips to the `clips/` prefix in S3.

### Stage 5: Video Assembly

- **Service:** Shotstack Cloud Video Editing API
- Combines generated clips with curated brand product shots.
- Adds voiceover audio, background music, and transitions.
- Produces the final assembled MP4 advertisement.

### Stage 6: Status Update

- Updates the DynamoDB Jobs table with `COMPLETE` status and `finalVideoUrl`, or `FAILED` with an error message.

## Configuration

| Environment Variable | Description |
|---------------------|-------------|
| `JOBS_TABLE_NAME` | DynamoDB Jobs table |
| `CLIP_CACHE_TABLE_NAME` | DynamoDB cache table for generated clips |
| `PRODUCT_DB_BUCKET` | S3 bucket for product metadata and assets |
| `OPENROUTER_API_KEY_PARAM` | SSM parameter path for OpenRouter key |
| `ELEVENLABS_API_KEY_PARAM` | SSM parameter path for ElevenLabs key |
| `HF_TOKEN_PARAM` | SSM parameter path for Hugging Face token |
| `SHOTSTACK_API_KEY_PARAM` | SSM parameter path for Shotstack key |
| `HF_VIDEO_SPACE` | Hugging Face Space ID (default: `Lightricks/LTX-2.5`) |
| `VIDEO_DURATION` | Generated clip duration in seconds (default: `5.0`) |
| `VIDEO_HEIGHT` | Generated clip height in pixels (default: `512`) |
| `VIDEO_WIDTH` | Generated clip width in pixels (default: `768`) |

## Runtime

- **Timeout:** 900 seconds (15 minutes)
- **Memory:** 1024 MB
- **Runtime:** Python 3.11

## IAM Permissions

- S3 read and write on the `adforge` bucket
- DynamoDB CRUD on Jobs and ClipCache tables
- SSM GetParameter for all API key parameters
