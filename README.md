# AdForge — QR-Based Product-Aware Advertisement Delivery Platform

AdForge is a product-aware, QR-based advertisement delivery platform that combines AI-assisted advertisement creation with product-specific video delivery. The system enables instant playback of targeted video advertisements by scanning product QR codes, backed by a secure serverless cloud infrastructure.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Problem Statement and Motivation](#2-problem-statement-and-motivation)
3. [Proposed System and Architecture](#3-proposed-system-and-architecture)
4. [System Workflow](#4-system-workflow)
5. [Flutter Mobile Application](#5-flutter-mobile-application)
6. [QR Code Scanning and Product Identification](#6-qr-code-scanning-and-product-identification)
7. [Product-to-Advertisement Mapping](#7-product-to-advertisement-mapping)
8. [AWS Lambda and API Gateway Backend](#8-aws-lambda-and-api-gateway-backend)
9. [Amazon S3 Video Storage and Delivery](#9-amazon-s3-video-storage-and-delivery)
10. [AI-Assisted Advertisement Generation Pipeline](#10-ai-assisted-advertisement-generation-pipeline)
11. [Advertisement Playback and User Experience](#11-advertisement-playback-and-user-experience)
12. [Technologies, Libraries and Frameworks](#12-technologies-libraries-and-frameworks)
13. [Repository Structure](#13-repository-structure)
14. [Installation and Environment Setup](#14-installation-and-environment-setup)
15. [Configuration and API Credentials](#15-configuration-and-api-credentials)
16. [Build and Execution Instructions](#16-build-and-execution-instructions)
17. [API Reference](#17-api-reference)
18. [Testing and Validation](#18-testing-and-validation)
19. [Current Limitations and Future Enhancements](#19-current-limitations-and-future-enhancements)

---

## 1. Project Overview

AdForge addresses the challenge of delivering contextually relevant video advertisements to consumers at the point of product interaction. The platform provides two complementary workflows:

- **Primary workflow (production):** A QR code-driven advertisement delivery system that maps physical product identifiers to pre-produced video advertisements stored in Amazon S3, delivered securely through presigned URLs.
- **Experimental workflow:** An AI-assisted advertisement generation pipeline that uses large language models for creative direction, text-to-speech synthesis for voiceovers, and cloud-based video assembly.

The production system is built as a cross-platform Flutter mobile application communicating with a serverless AWS backend comprising multiple Lambda functions, API Gateway, DynamoDB, and S3.

### Objectives

- Design and implement a mobile application capable of scanning product QR codes and identifying products from a centralised catalogue.
- Build a secure serverless backend that maps product identifiers to advertisement assets stored in cloud object storage.
- Deliver targeted video advertisements to users immediately upon product identification.
- Explore AI-assisted advertisement content generation as an extensible capability.
- Demonstrate a complete end-to-end software system spanning mobile development, cloud infrastructure, and media delivery.

---

## 2. Problem Statement and Motivation

Traditional advertising channels deliver generic content to broad audiences without awareness of which specific product a consumer is currently evaluating. At the point of sale or product interaction, there is no mechanism to deliver a targeted, product-specific video advertisement that matches the exact item a consumer is examining.

AdForge solves this by embedding product identity into QR codes affixed to physical products. When a consumer scans the QR code with the AdForge mobile application, the system identifies the product and immediately delivers a video advertisement tailored to that specific product — bridging the gap between physical product presence and digital advertising content.

---

## 3. Proposed System and Architecture

The system follows a three-tier architecture: a Flutter mobile client, a serverless AWS backend, and cloud-based storage and AI services.

```mermaid
flowchart TD
    subgraph Client["Flutter Mobile Application"]
        QR["QR Scanner\n(mobile_scanner)"]
        PM["Product Matcher\n(Product.findByQrId)"]
        AP["AppProvider\n(State Management)"]
        VP["Video Player\n(video_player)"]
    end

    subgraph AWS["AWS Cloud Backend"]
        APIGW["API Gateway"]
        AVF["AdVideoFunction\nLambda"]
        FF["ForgeFunction\nLambda"]
        WF["WorkerFunction\nLambda"]
        SF["StatusFunction\nLambda"]
        DDB["DynamoDB\n(Jobs Table)"]
        S3["S3 Bucket\n(adforge)"]
        SSM["SSM Parameter\nStore"]
    end

    subgraph AI["AI Services (Experimental)"]
        GEM["OpenRouter\n(Gemini Flash)"]
        EL["ElevenLabs\nTTS"]
        SS["Shotstack\nVideo Assembly"]
    end

    QR -->|"Decoded QR value"| PM
    PM -->|"Product identified"| AP
    AP -->|"GET /products/{id}/advertisement"| APIGW
    APIGW --> AVF
    AVF -->|"Generate presigned URL"| S3
    AVF -->|"Return videoUrl"| APIGW
    APIGW -->|"Presigned S3 URL"| AP
    AP --> VP

    AP -.->|"POST /forge (experimental)"| APIGW
    APIGW -.-> FF
    FF -.-> DDB
    FF -.->|"Async invoke"| WF
    WF -.-> SSM
    WF -.-> GEM
    WF -.-> EL
    WF -.-> SS
    WF -.-> S3
    WF -.-> DDB
    APIGW -.-> SF
    SF -.-> DDB
```

> **Solid lines** represent the active production workflow (QR → presigned URL → video playback).
> **Dashed lines** represent the experimental AI-assisted generation pipeline.

---

## 4. System Workflow

### Production Workflow (QR-Based Advertisement Delivery)

```mermaid
sequenceDiagram
    participant U as User
    participant App as Flutter App
    participant APIGW as API Gateway
    participant AVF as AdVideoFunction
    participant S3 as Amazon S3

    U->>App: Scan product QR code
    App->>App: Decode QR → match Product ID
    App->>App: Show anticipation screen (8s progress bar)
    App->>APIGW: GET /products/{productId}/advertisement
    APIGW->>AVF: Invoke Lambda
    AVF->>S3: Generate presigned URL for ads/{file}.mp4
    S3-->>AVF: Presigned URL (1-hour expiry)
    AVF-->>APIGW: {videoUrl, productName, productId}
    APIGW-->>App: 200 OK with presigned URL
    App->>App: Progress bar reaches 100%
    App->>App: Initialise video player with presigned URL
    App->>U: Play product advertisement
```

**Step-by-step:**

1. The user opens the AdForge app and navigates to the Scan tab.
2. The device camera scans a QR code using the `mobile_scanner` package.
3. The decoded QR value is matched against the centralised product catalogue (`Product.findByQrId`).
4. If the product is not recognised, an error message is displayed. No fallback to another product occurs.
5. If the product is recognised and has an associated advertisement, the app navigates to the Results tab showing an animated anticipation screen with a progress bar filling from 0% to 100% over 8 seconds.
6. In parallel, the app requests a presigned S3 URL from the backend via `GET /products/{productId}/advertisement`.
7. The `AdVideoFunction` Lambda looks up the product's S3 object key and generates a time-limited presigned URL.
8. Once the progress bar completes and the URL has been received, the video player initialises and playback begins automatically.
9. The user can download the video to their device gallery or share it via the native share sheet.

### Experimental Workflow (AI-Assisted Generation)

When a product does not have a pre-uploaded advertisement, the app can optionally route through a context screen where the user provides marketing context. This triggers the AI generation pipeline:

1. `POST /forge` creates a job in DynamoDB and asynchronously invokes the Worker Lambda.
2. The Worker Lambda generates a creative blueprint via OpenRouter (Gemini Flash), synthesises a voiceover via ElevenLabs, and assembles the final video via Shotstack.
3. The client polls `GET /status/{jobId}` until the job completes or fails.

> **Note:** The AI generation pipeline is implemented in the codebase but is not used in the current production workflow. All three registered products use pre-uploaded advertisements.

---

## 5. Flutter Mobile Application

The mobile application is built with Flutter (Dart) and targets Android and iOS. It uses a four-tab `PageView` layout with provider-based state management.

### Tab Structure

| Index | Tab | Screen | Purpose |
|-------|-----|--------|---------|
| 0 | Home | `HomeScreen` | Dashboard with branding and recent activity log |
| 1 | Scan | `ScannerScreen` | Camera-based QR code scanner |
| 2 | Context | `ContextScreen` | Marketing context input (AI generation path) |
| 3 | Results | `ResultsScreen` | Anticipation animation and video playback |

### Key Components

- **`AppProvider`** — Central state manager. Holds scanned product, video URL, generation status, progress state, and navigation control.
- **`ApiService`** — HTTP client communicating with the AWS API Gateway. Provides `getAdVideoUrl()`, `startVideoGenerationJob()`, and `checkJobStatus()`.
- **`Product` model** — Defines the product catalogue with QR identifiers, product metadata, and advertisement URLs. Provides `findByQrId()` for lookup.

### Dependencies

| Package | Purpose |
|---------|---------|
| `provider` | State management |
| `mobile_scanner` | QR code scanning |
| `video_player` | MP4 video playback |
| `dio` | HTTP client for file downloads |
| `http` | HTTP client for API calls |
| `gal` | Save video to device gallery |
| `share_plus` | Native share sheet |
| `image_picker` | Store image upload |
| `path_provider` | Temporary file storage |
| `permission_handler` | Runtime permissions |

---

## 6. QR Code Scanning and Product Identification

The scanning module uses the `mobile_scanner` package to access the device camera and decode QR code payloads in real time.

### Identification Logic

```dart
final product = Product.findByQrId(barcodeValue);

if (product == null) {
  // Show error — unknown product
  return;
}

// Product identified — proceed to ad playback
await provider.setScannedProduct(product);
```

- The decoded QR string is matched exactly against `Product.sampleProducts` using `Product.findByQrId()`.
- **No fallback behaviour exists.** If the QR code does not match any registered product, an error snackbar is displayed and no navigation occurs.
- A processing guard (`_isProcessing`) prevents duplicate scans from triggering multiple navigations.

---

## 7. Product-to-Advertisement Mapping

The product catalogue is defined centrally in `frontend/lib/models/product.dart`. Each product entry contains a QR identifier, product metadata, and an optional advertisement URL.

### Current Registered Products

| QR Identifier | Product Name | S3 Object Key | Advertisement File |
|---------------|-------------|---------------|-------------------|
| `PROD-S24ULTRA` | Galaxy S24 Ultra | `ads/s24.mp4` | Smartphone advertisement |
| `PROD-QN900D-TV` | Samsung Neo QLED 8K TV | `ads/tv.mp4` | Television advertisement |
| `PROD-WW12T504DAB` | Bespoke AI™ EcoBubble™ Washer | `ads/wm.mp4` | Washing machine advertisement |

### Adding a New Product

To register a new product:

1. Add a `Product` entry in `Product.sampleProducts` (frontend) with the QR identifier and `adUrl`.
2. Add the corresponding entry in `PRODUCT_AD_MAP` in `backend/ad_video_function/app.py` with the S3 key.
3. Upload the MP4 file to the `ads/` prefix in the `adforge` S3 bucket.
4. Generate a QR code containing the exact product identifier string.

The mapping is intentionally centralised to simplify maintenance when adding or modifying products.

---

## 8. AWS Lambda and API Gateway Backend

The backend is deployed as an AWS Serverless Application Model (SAM) stack. All Lambda functions run Python 3.11 on x86_64 architecture.

### Lambda Functions

| Function | Handler | Timeout | Purpose |
|----------|---------|---------|---------|
| `AdVideoFunction` | `ad_video_function/app.lambda_handler` | 10s | Returns presigned S3 URL for a product's advertisement |
| `ForgeFunction` | `forge_function/app.lambda_handler` | 29s | Accepts ad generation requests, creates DynamoDB job, invokes Worker |
| `StatusFunction` | `status_function/app.lambda_handler` | 29s | Returns job status from DynamoDB |
| `WorkerFunction` | `worker_function/app.lambda_handler` | 900s | Executes the AI generation pipeline (experimental) |
| `AudioTestFunction` | `worker_function/app.audio_test_lambda_handler` | 120s | Blueprint + voiceover only, no video (testing) |

### API Gateway Endpoints

| Method | Path | Function | Description |
|--------|------|----------|-------------|
| `GET` | `/products/{productId}/advertisement` | `AdVideoFunction` | Returns presigned S3 URL for product ad |
| `POST` | `/forge` | `ForgeFunction` | Starts an AI ad generation job |
| `GET` | `/status/{jobId}` | `StatusFunction` | Polls job status |
| `POST` | `/forge-audio-test` | `AudioTestForgeFunction` | Starts audio-only test job |

### AWS Resources

| Resource | Type | Purpose |
|----------|------|---------|
| `JobsTable` | DynamoDB (on-demand) | Tracks job status, request data, and results |
| `ClipCacheTable` | DynamoDB (on-demand) | Caches generated video clips by prompt hash |
| `adforge` | S3 Bucket | Stores advertisement MP4s, generated assets, and product shots |

---

## 9. Amazon S3 Video Storage and Delivery

Advertisement videos are stored in a private S3 bucket (`adforge`) under the `ads/` prefix. Direct public access is not permitted.

### Secure Delivery via Presigned URLs

The `AdVideoFunction` Lambda generates time-limited presigned URLs that grant temporary read access to specific S3 objects. Each URL expires after 3600 seconds (1 hour).

```
Client → API Gateway → AdVideoFunction → S3.generate_presigned_url() → Client
```

This approach ensures:
- S3 bucket remains private; no public access policies are required.
- AWS credentials are never exposed to the mobile client.
- Each URL is scoped to a single object and expires automatically.
- Video playback works on any standard HTTP video player.

### Bucket Structure

```
s3://adforge/
├── ads/
│   ├── s24.mp4          # Galaxy S24 Ultra advertisement
│   ├── tv.mp4           # Neo QLED 8K TV advertisement
│   └── wm.mp4           # EcoBubble Washer advertisement
├── curated_clips/       # Brand product shots (experimental pipeline)
├── audio/               # Generated voiceovers (experimental pipeline)
└── clips/               # Generated video clips (experimental pipeline)
```

---

## 10. AI-Assisted Advertisement Generation Pipeline

> **Implementation status:** The AI generation pipeline is fully implemented in `worker_function/app.py` but is not invoked by the current production QR-to-advertisement workflow. It remains available for future use or demonstration.

The experimental pipeline consists of four stages:

### Stage 1: Creative Blueprint Generation

- **Service:** OpenRouter API (Google Gemini Flash model)
- **Input:** Product name, marketing context, product metadata from `product_db.json`
- **Output:** A structured JSON blueprint containing scene descriptions, voiceover script, and voice selection

### Stage 2: Voiceover Synthesis

- **Service:** ElevenLabs Text-to-Speech API
- **Model:** `eleven_flash_v2_5`
- **Voices:** Liam (`TX3LPaxmHKxFdv7VOQHJ`), Eric (`cjVigY5qzO86Huf0OWal`), Bella (`hpp4J3VqNfWAUOO0d1Us`), Jessica (`cgSgspJ2msm6clMCkdW9`)
- **Output:** MP3 voiceover uploaded to S3

### Stage 3: Video Clip Generation (Experimental)

- **Service:** Hugging Face Spaces (Lightricks/LTX-2.5) via Gradio client
- **Parameters:** 5.0s duration, 768×512 resolution
- **Output:** Individual scene clips uploaded to S3

### Stage 4: Video Assembly

- **Service:** Shotstack Cloud Video Editing API
- **Input:** Generated clips, curated product shots, voiceover audio
- **Output:** Assembled MP4 advertisement with transitions and audio

---

## 11. Advertisement Playback and User Experience

### Anticipation Screen

Upon scanning a valid product QR code, the app displays an animated anticipation screen for 8 seconds before playback begins. This screen features:

- An animated orbital loading indicator with particles and pulsing effects (`InteractiveLoadingWidget`)
- A progress bar that fills smoothly from 0% to 100% over the anticipation period
- Percentage text updating in real time
- Contextual status messages that change at 30%, 60%, and 90% milestones

The presigned URL is fetched from the backend in parallel during this period. Video playback begins only after both the progress bar reaches 100% and the URL has been successfully retrieved.

### Video Player

- Built with the `video_player` Flutter package.
- Supports tap-to-pause/play with an animated overlay icon.
- Auto-plays and loops upon initialisation.
- Handles aspect ratio dynamically based on video dimensions.
- Displays loading indicator during buffering.
- Shows error state if video fails to load.

### Download and Share

- **Download:** Uses `dio` to download the MP4 to a temporary file, then `gal` to save it to the device gallery under the "Ad-Forge" album.
- **Share:** Downloads the MP4 and shares it via the native share sheet using `share_plus`.
- Both actions display loading indicators and handle errors with snackbar notifications.

---

## 12. Technologies, Libraries and Frameworks

### Frontend

| Technology | Version / Package | Purpose |
|-----------|------------------|---------|
| Flutter | ≥ 3.10.0 | Cross-platform mobile framework |
| Dart | ≥ 3.0.0 | Programming language |
| `provider` | ^6.1.2 | State management |
| `mobile_scanner` | ^5.1.0 | QR code scanning |
| `video_player` | ^2.8.6 | Video playback |
| `dio` | ^5.4.3 | HTTP file downloads |
| `http` | ^0.13.6 | REST API communication |
| `gal` | ^2.3.0 | Gallery save |
| `share_plus` | ^9.0.0 | Native sharing |
| `image_picker` | ^1.1.2 | Image selection |
| `path_provider` | ^2.1.3 | File system paths |

### Backend

| Technology | Purpose |
|-----------|---------|
| AWS SAM | Infrastructure as Code |
| AWS Lambda (Python 3.11) | Serverless compute |
| AWS API Gateway | REST API routing |
| AWS DynamoDB | Job status tracking |
| AWS S3 | Video and asset storage |
| AWS SSM Parameter Store | Secure API key storage |
| boto3 | AWS SDK for Python |

### AI Services (Experimental Pipeline)

| Service | Purpose |
|---------|---------|
| OpenRouter (Gemini Flash) | Creative blueprint generation |
| ElevenLabs | Text-to-speech voiceover |
| Shotstack | Cloud video assembly |
| Hugging Face Spaces (LTX-2.5) | Text-to-video generation |

---

## 13. Repository Structure

```
Adforge/
├── README.md                          # This file
├── frontend/                          # Flutter mobile application
│   ├── README.md
│   ├── pubspec.yaml                   # Dependencies and configuration
│   ├── lib/
│   │   ├── main.dart                  # App entry point and navigation shell
│   │   ├── models/
│   │   │   └── product.dart           # Product catalogue and data models
│   │   ├── providers/
│   │   │   └── app_provider.dart      # Central state management
│   │   ├── screens/
│   │   │   ├── home_screen.dart       # Dashboard and activity log
│   │   │   ├── scanner_screen.dart    # QR code scanner
│   │   │   ├── context_screen.dart    # Marketing context input
│   │   │   └── results_screen.dart    # Anticipation and video playback
│   │   ├── services/
│   │   │   └── api_service.dart       # Backend API client
│   │   ├── theme/
│   │   │   └── app_theme.dart         # UI theme definitions
│   │   └── widgets/
│   │       └── loading_animation.dart # Animated loading indicators
│   └── assets/                        # App icons and images
├── backend/                           # AWS serverless backend
│   ├── README.md
│   ├── template.yaml                  # SAM infrastructure template
│   ├── samconfig.toml                 # Deployment configuration
│   ├── product_db.json                # Product metadata catalogue
│   ├── ad_video_function/             # Presigned URL Lambda
│   │   ├── README.md
│   │   ├── app.py
│   │   └── requirements.txt
│   ├── forge_function/                # Job creation Lambda
│   │   ├── README.md
│   │   ├── app.py
│   │   └── requirements.txt
│   ├── worker_function/               # AI pipeline Lambda
│   │   ├── README.md
│   │   ├── app.py
│   │   └── requirements.txt
│   └── status_function/               # Job status Lambda
│       ├── README.md
│       ├── app.py
│       └── requirements.txt
```

---

## 14. Installation and Environment Setup

### Prerequisites

| Requirement | Installation |
|------------|-------------|
| Flutter SDK ≥ 3.10.0 | [flutter.dev/docs/get-started/install](https://flutter.dev/docs/get-started/install) |
| Dart SDK ≥ 3.0.0 | Included with Flutter |
| AWS CLI v2 | [docs.aws.amazon.com/cli](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) |
| AWS SAM CLI | [docs.aws.amazon.com/sam](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html) |
| Python 3.11 | Required for Lambda runtime |
| Android Studio / Xcode | For mobile emulator and build toolchain |
| An AWS account | With IAM credentials configured |

### Clone the Repository

```bash
git clone <repository-url>
cd Adforge
```

---

## 15. Configuration and API Credentials

### AWS Credentials

Configure an AWS CLI profile with access to the target AWS account:

```bash
aws configure --profile adforge-new
```

### SSM Parameter Store

The backend retrieves API keys from AWS Systems Manager Parameter Store. Store the following parameters before deployment:

| Parameter Path | Description |
|---------------|-------------|
| `/ad-forge/openrouter-api-key` | OpenRouter API key (Gemini Flash access) |
| `/ad-forge/elevenlabs-api-key` | ElevenLabs TTS API key |
| `/ad-forge/hf-token` | Hugging Face access token |
| `/ad-forge/shotstack-api-key` | Shotstack video assembly API key |

```bash
aws ssm put-parameter \
  --name "/ad-forge/openrouter-api-key" \
  --value "YOUR_API_KEY_HERE" \
  --type SecureString \
  --profile adforge-new
```

> **Note:** The `AdVideoFunction` (presigned URL endpoint) does not require any external API keys. Only an S3 read policy is needed, which is configured automatically by the SAM template.

### Frontend API Base URL

The API Gateway base URL is configured in `frontend/lib/services/api_service.dart`:

```dart
static const String _baseUrl =
    'https://<api-id>.execute-api.ap-south-1.amazonaws.com/Prod';
```

Update this value with the API Gateway URL output from the SAM deployment.

---

## 16. Build and Execution Instructions

### Backend Deployment

```bash
cd backend/

# Validate the SAM template
sam validate

# Build all Lambda functions
sam build

# Deploy to AWS (first time — use --guided for interactive setup)
sam deploy --guided --profile adforge-new

# Subsequent deployments
sam deploy --profile adforge-new
```

The deployment outputs the API Gateway base URL. Update the Flutter `ApiService._baseUrl` with this value.

### Frontend — Run in Development

```bash
cd frontend/

# Install dependencies
flutter pub get

# Run on a connected device or emulator
flutter run
```

### Frontend — Build Release APK

```bash
cd frontend/

# Analyse for errors
flutter analyze

# Build release APK
flutter build apk --release
```

The APK is generated at `frontend/build/app/outputs/flutter-apk/app-release.apk`.

### Frontend — Build iOS

```bash
cd frontend/

flutter build ios --release
```

---

## 17. API Reference

### GET `/products/{productId}/advertisement`

Returns a presigned S3 URL for a product's pre-uploaded advertisement.

**Request:**
```
GET /products/PROD-S24ULTRA/advertisement
```

**Success Response (200):**
```json
{
  "videoUrl": "https://adforge.s3.ap-south-1.amazonaws.com/ads/s24.mp4?X-Amz-...",
  "productName": "Galaxy S24 Ultra",
  "productId": "PROD-S24ULTRA"
}
```

**Not Found (404):**
```json
{
  "error": "Product not found",
  "productId": "UNKNOWN-ID"
}
```

### POST `/forge`

Starts an asynchronous AI advertisement generation job.

**Request Body:**
```json
{
  "sku": "PROD-S24ULTRA",
  "user_context": "A festive season ad targeting young professionals"
}
```

**Success Response (202):**
```json
{
  "jobId": "a1b2c3d4-e5f6-7890-1234-567890abcdef",
  "status": "PROCESSING"
}
```

### GET `/status/{jobId}`

Polls the status of a generation job.

**Responses:**
```json
{"status": "PENDING"}
{"status": "COMPLETE", "finalVideoUrl": "https://..."}
{"status": "FAILED", "errorMessage": "..."}
```

---

## 18. Testing and Validation

### QR Code Testing

Generate QR codes containing the following exact string payloads:

| QR Payload | Expected Result |
|-----------|----------------|
| `PROD-S24ULTRA` | Plays Galaxy S24 Ultra advertisement |
| `PROD-QN900D-TV` | Plays Neo QLED 8K TV advertisement |
| `PROD-WW12T504DAB` | Plays EcoBubble Washer advertisement |
| `UNKNOWN-CODE` | Displays error snackbar, no navigation |

### Backend Validation

```bash
cd backend/

# Validate SAM template syntax
sam validate

# Build all functions
sam build

# Test a function locally (requires Docker)
sam local invoke AdVideoFunction --event events/test_event.json
```

### Flutter Validation

```bash
cd frontend/

# Static analysis
flutter analyze

# Run unit tests
flutter test
```

### GitHub Actions CI/CD

The workflow in `.github/workflows/ci-cd.yml` runs on pushes to branches and
pull requests targeting `main`. It analyzes and tests the Flutter app, builds an
Android debug APK, runs backend unit tests, validates the SAM template, and
builds the Lambda packages. Pushes to `main` also publish the APK as a
downloadable Actions artifact; it is a debug build for preview/testing, not a
store-signed release.

The AWS staging deployment is disabled by default. To enable it:

1. Configure an AWS IAM role that trusts GitHub Actions OIDC for this repository
   and the `staging` GitHub environment, with the permissions required by SAM
   to deploy the stack.
2. Add `AWS_ROLE_ARN` as a secret for the `staging` environment.
3. Add the repository Actions variable `AWS_DEPLOY_ENABLED` with the value
   `true`. Add required reviewers to the `staging` environment if deployment
   approval is desired.

After these settings are in place, a successful push to `main` deploys the
`adforge-staging` SAM stack and runs an API smoke test. The staging template
currently references the existing `adforge` S3 bucket and SSM parameter names;
use isolated staging data and secrets before exercising the experimental
generation endpoints. Production deployments and mobile app-store publishing
are not automated by this workflow.

---

## 19. Current Limitations and Future Enhancements

### Current Limitations

- The product catalogue is statically defined in the Flutter client and Lambda function code. Adding products requires a code update and redeployment.
- The AI video generation pipeline depends on external services (Hugging Face ZeroGPU, Shotstack) that have usage quotas and rate limits.
- QR code payloads must exactly match registered product identifiers; no fuzzy matching or URL-based QR formats are supported.
- Video advertisements are limited to MP4 format.
- The anticipation screen duration is fixed at 8 seconds regardless of network conditions.

### Future Enhancements

- **Dynamic product catalogue:** Migrate the product-to-advertisement mapping to a DynamoDB table or external configuration, enabling runtime updates without redeployment.
- **CloudFront CDN:** Add a CloudFront distribution in front of the S3 bucket for lower-latency video delivery and caching.
- **Analytics and tracking:** Record scan events, playback completions, and user engagement metrics.
- **Multi-language support:** Extend the AI generation pipeline to produce advertisements in regional languages.
- **Admin dashboard:** Build a web-based interface for managing products, uploading advertisements, and monitoring usage.
- **Offline caching:** Cache previously viewed advertisements on the device for offline playback.
- **A/B testing:** Support multiple advertisement variants per product with configurable rotation.

---

## License

This project is developed as an academic software engineering project.
