import json
import os
import boto3
import requests
import time
import uuid
import random
from gradio_client import Client as GradioClient
from threading import Thread
import hashlib
from decimal import Decimal

# ---------------------------------------------------------------------------
# Voice options for ElevenLabs TTS – randomly selected per forge
# ---------------------------------------------------------------------------
VOICE_OPTIONS = {
    "liam": "TX3LPaxmHKxFdv7VOQHJ",
    "eric": "cjVigY5qzO86Huf0OWal",
    "bella": "hpp4J3VqNfWAUOO0d1Us",
    "jessica": "cgSgspJ2msm6clMCkdW9",
}

# ---------------------------------------------------------------------------
# LTX Video generation defaults (via HuggingFace Space – free ZeroGPU)
# ---------------------------------------------------------------------------
HF_VIDEO_SPACE = os.environ.get("HF_VIDEO_SPACE", "Lightricks/LTX-2.5")
VIDEO_DURATION = float(os.environ.get("VIDEO_DURATION", "5.0"))
VIDEO_HEIGHT = int(os.environ.get("VIDEO_HEIGHT", "512"))
VIDEO_WIDTH = int(os.environ.get("VIDEO_WIDTH", "768"))

# ---------------------------------------------------------------------------
# AWS clients (initialized at module level for Lambda warm-start reuse)
# ---------------------------------------------------------------------------
s3 = boto3.client("s3")
ssm = boto3.client("ssm")
dynamodb = boto3.resource("dynamodb")


# ===================================================================
# UTILITY: Retrieve secrets from AWS Systems Manager Parameter Store
# ===================================================================
def get_secret(param_name):
    """
    Retrieves a secret API key securely from AWS Systems Manager Parameter Store.
    """
    try:
        response = ssm.get_parameter(Name=param_name, WithDecryption=True)
        return response["Parameter"]["Value"]
    except Exception as e:
        print(f"Error retrieving secret {param_name}: {e}")
        raise


# ===================================================================
# STAGE 1: Generate the ad blueprint via OpenRouter (Nemotron / LLM)
# ===================================================================
def generate_ad_blueprint(product_data, user_context, api_key, language_preference):
    """
    Acts as an AI Creative Director, using an LLM to generate a complete ad blueprint.

    Returns:
        dict: Contains 'acts' (3 visual prompts), 'voiceover_script', and 'voice_id'.
    """
    print(f"Generating multilingual ad blueprint for language: {language_preference}...")

    # Randomly select a voice for this forge
    selected_voice_name = random.choice(list(VOICE_OPTIONS.keys()))
    selected_voice_id = VOICE_OPTIONS[selected_voice_name]
    print(f"Randomly selected voice: {selected_voice_name} ({selected_voice_id})")

    language_examples = {
        "Kannada": "ಈಗ ನಿಮ್ಮ ನೆಚ್ಚಿನ ಧಾರಾವಾಹಿಯನ್ನು ಸ್ಯಾಮ್ಸಂಗ್ ಟಿವಿಯಲ್ಲಿ ನೋಡಿ.",
        "Hindi": "अब, अपने पसंदीदा शो का आनंद सैमसंग टीवी पर लें।",
        "Marathi": "आता, तुमचा आवडता शो सॅमसंग टीव्हीवर बघा.",
        "Tamil": "இப்போது, உங்களுக்குப் பிடித்த நிகழ்ச்சியை சாம்சங் டிவியில் பாருங்கள்.",
        "Telugu": "ఇప్పుడు, మీకు ఇష్టమైన కార్యక్రమాన్ని శాంసంగ్ టీవీలో చూడండి.",
    }

    style_example = language_examples.get(
        language_preference, "The script must be in clear, conversational English."
    )

    prompt = f"""
    You are an expert but cautious creative director and a linguistics expert for Samsung ads. The total ad length will be 26 seconds, with the final 2 seconds being a silent branding outro.
    Your primary goal is to generate a blueprint with visual prompts that are safe and will not be flagged by downstream AI content filters.

    Your task is to generate a complete creative blueprint as a single, valid JSON object.
    The object must contain exactly these fields:
    - "acts": an array of exactly 3 vivid visual prompts for a text-to-video model.
       ## IMPORTANT CONSTRAINT ##
       These prompts must be carefully written to avoid content policy violations. 
       - Use neutral, descriptive language.
       - AVOID words related to impact, drama, or conflict (e.g., "shot", "dramatic", "tension", "hit").
       - INSTEAD, use safer synonyms (e.g., "a view of", "a scene showing", "an exciting moment", "connecting with the ball").
       - Focus on the product, scenery, and positive emotions.
    - "voiceover_script": a cohesive script in {language_preference}, timed for approximately 17-18 seconds.
        - The script MUST use the native script (e.g., Kannada script, Hindi script).
        - THE Script  must include all the UPSTRESS  and DOWNSTRESS.
        - The language MUST be natural and conversational.
        - **Follow this style example:** '{style_example}'
    - "voice_id": Always return this exact ElevenLabs voice ID: "{selected_voice_id}".

    Product Name: {product_data.get('productName')}
    User Context: {user_context}
    Allowed Voice ID: {selected_voice_id}

    Your output MUST be a single, valid JSON object. Do not add any explanation.
    """

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://ad-forge-hackathon",
        "X-Title": "Samsung Ad-Forge",
    }

    payload = {
        "model": "nvidia/nemotron-3-ultra-550b-a55b:free",
        "messages": [{"role": "user", "content": prompt}],
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "ad_blueprint",
                "strict": True,
                "schema": {
                    "type": "object",
                    "properties": {
                        "acts": {
                            "type": "array",
                            "items": {"type": "string"},
                            "minItems": 3,
                            "maxItems": 3,
                        },
                        "voiceover_script": {"type": "string"},
                        "voice_id": {"type": "string"},
                    },
                    "required": ["acts", "voiceover_script", "voice_id"],
                    "additionalProperties": False,
                },
            },
        },
    }

    response = requests.post(
        "https://openrouter.ai/api/v1/chat/completions", headers=headers, json=payload
    )

    if response.status_code != 200:
        print(f"Error from LLM API: {response.text}")
    response.raise_for_status()

    # Normalize model output before the downstream video and voice stages consume it.
    blueprint_str = response.json()["choices"][0]["message"]["content"]
    blueprint = json.loads(blueprint_str)
    print(f"Blueprint keys returned by model: {list(blueprint.keys())}")

    acts = (
        blueprint.get("acts")
        or blueprint.get("scenes")
        or blueprint.get("visual_prompts")
        or blueprint.get("video_prompts")
    )
    if not blueprint:
        product_name = product_data.get("productName", "the product")
        acts = [
            f"A polished product showcase of {product_name}, clean studio lighting, premium commercial style.",
            f"A lifestyle scene featuring {product_name} in use, warm festive lighting, natural movement, premium commercial style.",
            f"A close product detail of {product_name}, elegant composition, crisp highlights, premium commercial style.",
        ]
        blueprint = {
            "acts": acts,
            "voiceover_script": (
                f"Discover {product_name}. Designed for the moments that matter, "
                "with innovation, style, and performance made for you."
            ),
        }
        print("Nemotron returned an empty blueprint; using deterministic fallback.")
        acts = blueprint["acts"]
    if isinstance(acts, dict):
        acts = list(acts.values())
    if not isinstance(acts, list):
        list_values = [value for value in blueprint.values() if isinstance(value, list)]
        if list_values:
            acts = list_values[0]
    if not isinstance(acts, list) or not acts:
        raise ValueError(
            f"Blueprint response missing video scenes; returned keys: {list(blueprint.keys())}"
        )
    while len(acts) < 3:
        acts.append(acts[-1])

    voiceover_script = (
        blueprint.get("voiceover_script")
        or blueprint.get("voiceover")
        or blueprint.get("narration")
    )
    if not isinstance(voiceover_script, str) or not voiceover_script.strip():
        raise ValueError("Blueprint response missing voiceover_script")

    normalized = dict(blueprint)
    normalized["acts"] = acts[:3]
    normalized["voiceover_script"] = voiceover_script
    normalized["voice_id"] = selected_voice_id
    return normalized


# ===================================================================
# STAGE 2: Generate voiceover via ElevenLabs
# ===================================================================
def generate_voiceover(script, voice_id, api_key, bucket_name):
    """
    Generates a voiceover using the ElevenLabs API and uploads it to S3.
    Uses eleven_flash_v2_5 model with the confirmed working voice IDs.
    """
    print(f"Generating voiceover with selected Voice ID: {voice_id}...")

    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    headers = {
        "Accept": "audio/mpeg",
        "Content-Type": "application/json",
        "xi-api-key": api_key,
    }
    payload = {
        "text": script,
        "model_id": "eleven_flash_v2_5",
        "voice_settings": {"stability": 0.5, "similarity_boost": 0.5},
    }

    response = requests.post(url, json=payload, headers=headers)
    response.raise_for_status()

    audio_key = f"audio/{uuid.uuid4()}.mp3"
    s3.put_object(
        Bucket=bucket_name,
        Key=audio_key,
        Body=response.content,
        ContentType="audio/mpeg",
    )

    audio_url = s3.generate_presigned_url(
        "get_object", Params={"Bucket": bucket_name, "Key": audio_key}, ExpiresIn=600
    )
    print(f"Voiceover uploaded to S3: {audio_key}")
    return audio_url


# ===================================================================
# STAGE 3: Generate video clips via HuggingFace LTX Space (free ZeroGPU)
# ===================================================================
def generate_video_clip_ltx(prompt, hf_token, results_list, index, bucket_name, cache_table):
    """
    Generates a single video clip using the Lightricks LTX HuggingFace Space
    via the gradio_client. Uses free ZeroGPU allocation.

    The LTX-2.5 Space API (/run endpoint) supports pure text-to-video when
    image_path is set to None.

    Args:
        prompt (str): The text prompt for the video generation.
        hf_token (str): HuggingFace token for Space authentication.
        results_list (list): A shared list to store output video bytes.
        index (int): The index in the list to store the result.
        bucket_name (str): S3 bucket for clip caching.
        cache_table: DynamoDB table for prompt-based caching.
    """
    clip_start = time.time()
    print(f"[Clip {index+1}] Starting LTX video generation...")
    print(f"[Clip {index+1}] Space: {HF_VIDEO_SPACE}")
    print(f"[Clip {index+1}] Prompt: {prompt[:80]}...")
    print(f"[Clip {index+1}] Duration: {VIDEO_DURATION}s, Resolution: {VIDEO_WIDTH}x{VIDEO_HEIGHT}")

    try:
        # --- Check cache first ---
        prompt_hash = hashlib.sha256(prompt.encode()).hexdigest()
        cache_response = cache_table.get_item(Key={"promptHash": prompt_hash})
        if "Item" in cache_response:
            print(f"[Clip {index+1}] CACHE HIT for prompt: {prompt[:30]}...")
            s3_uri = cache_response["Item"]["s3_uri"]
            bucket = s3_uri.split("/")[2]
            key = "/".join(s3_uri.split("/")[3:])
            video_object = s3.get_object(Bucket=bucket, Key=key)
            results_list[index] = video_object["Body"].read()
            print(f"[Clip {index+1}] Loaded from cache in {time.time()-clip_start:.1f}s")
            return

        print(f"[Clip {index+1}] CACHE MISS – generating new clip via LTX Space...")

        # --- Connect to the HuggingFace Space ---
        # gradio_client 2.7.x uses `token=` (not `hf_token=`)
        client = GradioClient(HF_VIDEO_SPACE, token=hf_token)
        print(f"[Clip {index+1}] Connected to Space successfully")

        # --- Submit generation request ---
        # LTX-2.5 /run endpoint: text-to-video when image_path=None
        result = client.predict(
            prompt=prompt,
            image_path=None,          # None = pure text-to-video
            height=VIDEO_HEIGHT,
            width=VIDEO_WIDTH,
            duration_s=VIDEO_DURATION,
            seed=random.randint(0, 2147483647),
            decoder="conv",
            auto_len=False,
            randomize_seed=True,
            do_enhance=True,
            api_name="/run",
        )

        gen_elapsed = time.time() - clip_start
        print(f"[Clip {index+1}] Space returned result in {gen_elapsed:.1f}s")

        # --- Extract the video file path from the result tuple ---
        # Result format: (video_filepath, enhanced_prompt, seed_used, length_generated)
        video_path = None
        if isinstance(result, tuple) and len(result) >= 1:
            video_path = result[0]
            if len(result) >= 3:
                print(f"[Clip {index+1}] Seed used: {result[2]}")
            if len(result) >= 4:
                print(f"[Clip {index+1}] Length generated: {result[3]}")

        if not video_path or not os.path.exists(str(video_path)):
            raise Exception(
                f"LTX Space returned no video file. Result: {result}. "
                "This may indicate ZeroGPU quota exhaustion or Space unavailability."
            )

        # --- Read and validate the video file ---
        video_file_size = os.path.getsize(video_path)
        print(f"[Clip {index+1}] Video file: {video_path} ({video_file_size} bytes, {video_file_size/1024/1024:.2f} MB)")

        if video_file_size < 1000:
            raise Exception(
                f"Generated video file is suspiciously small ({video_file_size} bytes). "
                "The Space may have returned an error or empty video."
            )

        with open(video_path, "rb") as f:
            video_bytes = f.read()

        # --- Validate MP4 header ---
        if not (video_bytes[:4] == b'\x00\x00\x00' or video_bytes[4:8] == b'ftyp'):
            print(f"[Clip {index+1}] WARNING: File may not be valid MP4 (unexpected header)")

        # --- Upload to S3 cache ---
        clip_key = f"cached_clips/{prompt_hash}.mp4"
        s3.put_object(
            Bucket=bucket_name, Key=clip_key, Body=video_bytes, ContentType="video/mp4"
        )
        new_s3_uri = f"s3://{bucket_name}/{clip_key}"

        cache_table.put_item(
            Item={
                "promptHash": prompt_hash,
                "promptText": prompt,
                "s3_uri": new_s3_uri,
                "createdAt": int(time.time()),
                "space": HF_VIDEO_SPACE,
                "duration": str(VIDEO_DURATION),
            }
        )

        total_elapsed = time.time() - clip_start
        print(f"[Clip {index+1}] Complete! Generated and cached in {total_elapsed:.1f}s")
        results_list[index] = video_bytes

    except Exception as e:
        elapsed = time.time() - clip_start
        print(f"[Clip {index+1}] --- DETAILED ERROR after {elapsed:.1f}s ---")
        print(f"[Clip {index+1}] PROMPT: {prompt}")
        print(f"[Clip {index+1}] EXCEPTION TYPE: {type(e).__name__}")
        print(f"[Clip {index+1}] FULL ERROR: {e}")
        
        # Classify the error for better frontend messaging
        error_str = str(e).lower()
        if "quota" in error_str or "gpu" in error_str:
            print(f"[Clip {index+1}] DIAGNOSIS: ZeroGPU daily quota likely exhausted")
        elif "queue" in error_str or "timeout" in error_str:
            print(f"[Clip {index+1}] DIAGNOSIS: Space queue timeout – too many users")
        elif "unavailable" in error_str or "sleeping" in error_str:
            print(f"[Clip {index+1}] DIAGNOSIS: Space is sleeping or unavailable")
        
        print(f"[Clip {index+1}] -------------------------------------------")
        results_list[index] = None


# ===================================================================
# STAGE 4: Assemble the final video via Shotstack
# ===================================================================
def generate_final_video(clips, voiceover_url, music_url, api_key):
    """
    Assembles all generated and curated assets into a final video using the Shotstack API.
    """
    print("Assembling final, multi-track video with Shotstack...")
    url = "https://api.shotstack.io/v1/render"
    headers = {"x-api-key": api_key, "Content-Type": "application/json"}

    total_video_length = sum(c.get("length", 0) for c in clips)
    video_track = {"clips": clips}
    voiceover_track = {
        "clips": [
            {
                "asset": {"type": "audio", "src": voiceover_url, "volume": 1},
                "start": 0,
                "length": total_video_length - 2,
            }
        ]
    }
    music_track = {
        "clips": [
            {
                "asset": {"type": "audio", "src": music_url, "volume": 0.2},
                "start": 0,
                "length": total_video_length - 2,
            }
        ]
    }

    payload = {
        "timeline": {"tracks": [video_track, voiceover_track, music_track]},
        "output": {"format": "mp4", "resolution": "hd"},
    }

    response = requests.post(url, headers=headers, json=payload)
    if response.status_code != 201:
        print(f"Error from Shotstack API: {response.text}")
    response.raise_for_status()
    render_id = response.json()["response"]["id"]
    print(f"Shotstack render submitted: {render_id}")

    render_url = f"https://api.shotstack.io/v1/render/{render_id}"
    for attempt in range(36):  # Poll for up to 3 minutes
        time.sleep(5)
        status_response = requests.get(render_url, headers=headers)
        status = status_response.json()["response"]["status"]
        print(f"Shotstack render status (attempt {attempt+1}): {status}")
        if status == "done":
            final_url = status_response.json()["response"]["url"]
            print(f"Shotstack render complete: {final_url}")
            return final_url
        if status == "failed":
            print(f"Shotstack rendering failed: {status_response.text}")
            raise Exception("Video rendering failed in Shotstack.")
    raise Exception("Video rendering timed out after 3 minutes.")


# ===================================================================
# LAMBDA HANDLER: Full pipeline (blueprint + video + voiceover + assembly)
# ===================================================================
def lambda_handler(event, context):
    """
    The main handler for the long-running worker function.

    Pipeline:
    1. Fetch job details from DynamoDB
    2. Generate ad blueprint (OpenRouter/Nemotron)
    3. Generate voiceover (ElevenLabs) + video clips (LTX Space) in parallel
    4. Upload clips to S3
    5. Assemble final video (Shotstack)
    6. Update DynamoDB with result
    """
    job_id = ""
    try:
        # 1. Get Job ID from the trigger event
        job_id = event["jobId"]
        print(f"Worker started for Job ID: {job_id}")

        # 2. Setup: Get table name and API keys
        jobs_table_name = os.environ.get("JOBS_TABLE_NAME")
        cache_table_name = os.environ.get("CLIP_CACHE_TABLE_NAME")
        table = dynamodb.Table(jobs_table_name)
        cache_table = dynamodb.Table(cache_table_name)
        hf_token = get_secret(os.environ.get("HF_TOKEN_PARAM"))
        elevenlabs_key = get_secret(os.environ.get("ELEVENLABS_API_KEY_PARAM"))
        shotstack_key = get_secret(os.environ.get("SHOTSTACK_API_KEY_PARAM"))
        openrouter_key = get_secret(os.environ.get("OPENROUTER_API_KEY_PARAM"))

        # 3. Fetch Job Details from DynamoDB
        response = table.get_item(Key={"jobId": job_id})
        item = response.get("Item")
        if not item:
            raise Exception(f"Job {job_id} not found in DynamoDB.")

        request_body = item.get("requestBody", {})
        sku = request_body.get("sku")
        user_context = request_body.get("user_context")
        language_preference = request_body.get("language", "English")
        bucket_name = "adforge"

        # -- STAGE 1: GET DATA & BLUEPRINT --
        db_object = s3.get_object(Bucket=bucket_name, Key="product_db.json")
        product_database = json.loads(db_object["Body"].read().decode("utf-8"))
        product_data = product_database.get(sku)

        if not product_data:
            raise Exception(f"Product SKU '{sku}' not found in product database.")

        print("Generating ad blueprint...")
        ad_blueprint = generate_ad_blueprint(
            product_data, user_context, openrouter_key, language_preference
        )
        print(f"Blueprint generated: {len(ad_blueprint['acts'])} acts, voice_id={ad_blueprint['voice_id']}")

        # -- STAGE 2 & 3: GENERATE ASSETS IN PARALLEL --
        print("Generating voiceover and video clips in parallel...")
        threads = []
        video_clip_bytes = [None] * 3

        for i, act in enumerate(ad_blueprint["acts"]):
            prompt = act.get("prompt", "") if isinstance(act, dict) else str(act)
            thread = Thread(
                target=generate_video_clip_ltx,
                args=(prompt, hf_token, video_clip_bytes, i, bucket_name, cache_table),
            )
            threads.append(thread)
            thread.start()

        voiceover_url = generate_voiceover(
            ad_blueprint["voiceover_script"],
            ad_blueprint["voice_id"],
            elevenlabs_key,
            bucket_name,
        )

        for thread in threads:
            thread.join(timeout=600)  # 10-minute timeout per clip

        # Check for failures
        failed_clips = [i for i, b in enumerate(video_clip_bytes) if b is None]
        if failed_clips:
            raise Exception(
                f"Video clip(s) {[i+1 for i in failed_clips]} failed to generate. "
                "This may be due to ZeroGPU quota exhaustion, Space unavailability, "
                "or content policy restrictions. Check CloudWatch logs for details."
            )

        # --- STAGE 4: UPLOAD GENERATED CLIPS & GET URLS ---
        print("Uploading generated clips to S3...")
        video_clip_urls = []
        for idx, video_bytes in enumerate(video_clip_bytes):
            clip_key = f"generated_clips/{uuid.uuid4()}.mp4"
            s3.put_object(
                Bucket=bucket_name,
                Key=clip_key,
                Body=video_bytes,
                ContentType="video/mp4",
            )
            clip_url = s3.generate_presigned_url(
                "get_object",
                Params={"Bucket": bucket_name, "Key": clip_key},
                ExpiresIn=600,
            )
            video_clip_urls.append(clip_url)
            print(f"Clip {idx+1} uploaded: {clip_key} ({len(video_bytes)} bytes)")

        # -- STAGE 5: ASSEMBLE THE FINAL VIDEO --
        print("Assembling final video with Shotstack...")
        product_shot_urls = []
        product_shot_sources = product_data["product_shot_url"]
        if isinstance(product_shot_sources, str):
            product_shot_sources = [product_shot_sources]

        for s3_uri in product_shot_sources:
            bucket = s3_uri.split("/")[2]
            key = "/".join(s3_uri.split("/")[3:])
            product_shot_urls.append(
                s3.generate_presigned_url(
                    "get_object", Params={"Bucket": bucket, "Key": key}, ExpiresIn=600
                )
            )

        if not product_shot_urls:
            raise Exception(f"Product SKU '{sku}' has no product footage.")

        secondary_product_shot_url = product_shot_urls[
            min(1, len(product_shot_urls) - 1)
        ]

        samsung_logo_key = "curated_clips/samsung_name.mp4"
        samsung_logo_url = s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket_name, "Key": samsung_logo_key},
            ExpiresIn=600,
        )

        music_key = "music/background_music.mp3"
        music_url = s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket_name, "Key": music_key},
            ExpiresIn=600,
        )

        # Build the Shotstack timeline
        # Each AI clip = 5s, each product shot = 4-5s, logo outro = 2s
        timeline_clips = [
            {
                "asset": {"type": "video", "src": video_clip_urls[0]},
                "start": 0,
                "length": 5,
            },
            {
                "asset": {"type": "video", "src": product_shot_urls[0], "volume": 0},
                "start": 5,
                "length": 4,
            },
            {
                "asset": {"type": "video", "src": video_clip_urls[1]},
                "start": 9,
                "length": 5,
            },
            {
                "asset": {
                    "type": "video",
                    "src": secondary_product_shot_url,
                    "volume": 0,
                },
                "start": 14,
                "length": 5,
            },
            {
                "asset": {"type": "video", "src": video_clip_urls[2]},
                "start": 19,
                "length": 5,
            },
            {
                "asset": {"type": "video", "src": samsung_logo_url},
                "start": 24,
                "length": 2,
            },
        ]

        final_video_url = generate_final_video(
            timeline_clips, voiceover_url, music_url, shotstack_key
        )

        # 6. Update Job Status in DynamoDB with the final result
        print(f"Pipeline complete. Updating job {job_id} to COMPLETE.")
        table.update_item(
            Key={"jobId": job_id},
            UpdateExpression="SET #s = :status, finalVideoUrl = :url, updatedAt = :time",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":status": "COMPLETE",
                ":url": final_video_url,
                ":time": int(time.time()),
            },
        )

    except Exception as e:
        print(f"Worker failed for Job ID {job_id}. Error: {e}")
        jobs_table_name = os.environ.get("JOBS_TABLE_NAME")
        table = dynamodb.Table(jobs_table_name)
        table.update_item(
            Key={"jobId": event.get("jobId", "unknown")},
            UpdateExpression="SET #s = :status, errorMessage = :error",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":status": "FAILED", ":error": str(e)},
        )


# ===================================================================
# LAMBDA HANDLER: Audio-only test (blueprint + voiceover, no video)
# ===================================================================
def audio_test_lambda_handler(event, context):
    """
    TEMPORARY WORKER for testing blueprint and dynamic audio.
    It generates the blueprint and the voiceover, then stops.
    """
    job_id = ""
    try:
        job_id = event["jobId"]
        print(f"WORKER (Audio Test Mode) started for Job ID: {job_id}")

        jobs_table_name = os.environ.get("JOBS_TABLE_NAME")
        table = dynamodb.Table(jobs_table_name)

        openrouter_key = get_secret(os.environ.get("OPENROUTER_API_KEY_PARAM"))
        elevenlabs_key = get_secret(os.environ.get("ELEVENLABS_API_KEY_PARAM"))

        response = table.get_item(Key={"jobId": job_id})
        item = response.get("Item")
        if not item:
            raise Exception(f"Job {job_id} not found in DynamoDB.")

        request_body = item.get("requestBody", {})
        sku = request_body.get("sku")
        user_context = request_body.get("user_context")
        language_preference = request_body.get("language", "English")
        bucket_name = os.environ.get("PRODUCT_DB_BUCKET")
        db_object = s3.get_object(Bucket=bucket_name, Key="product_db.json")
        product_database = json.loads(db_object["Body"].read().decode("utf-8"))
        product_data = product_database.get(sku)

        ad_blueprint = generate_ad_blueprint(
            product_data, user_context, openrouter_key, language_preference
        )

        voiceover_url = generate_voiceover(
            ad_blueprint["voiceover_script"],
            ad_blueprint["voice_id"],
            elevenlabs_key,
            bucket_name,
        )

        print(f"Audio test complete. Updating job {job_id} to COMPLETE.")
        table.update_item(
            Key={"jobId": job_id},
            UpdateExpression="SET #s = :status, generatedAudioUrl = :url, blueprint = :bp, updatedAt = :time",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":status": "COMPLETE",
                ":url": voiceover_url,
                ":bp": ad_blueprint,
                ":time": int(time.time()),
            },
        )

    except Exception as e:
        print(f"Worker (Audio Test Mode) failed for Job ID {job_id}. Error: {e}")
        jobs_table_name = os.environ.get("JOBS_TABLE_NAME")
        table = dynamodb.Table(jobs_table_name)
        table.update_item(
            Key={"jobId": event.get("jobId", "unknown")},
            UpdateExpression="SET #s = :status, errorMessage = :error",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":status": "FAILED", ":error": str(e)},
        )
