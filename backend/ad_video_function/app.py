"""
AdForge – Ad Video URL Lambda
Returns a presigned S3 URL for a product's pre-uploaded advertisement video.

GET /products/{productId}/advertisement
→ 200  {"videoUrl": "<presigned_url>", "productName": "..."}
→ 404  {"error": "Product not found" | "No advertisement available"}
"""

import json
import os
import boto3
from botocore.exceptions import ClientError

S3_BUCKET = os.environ.get("AD_VIDEO_BUCKET", "adforge")
PRESIGN_EXPIRY = int(os.environ.get("PRESIGN_EXPIRY_SECONDS", "3600"))  # 1 hour

# Centralized product-to-ad mapping.
# To add a new product, add a new entry here.
PRODUCT_AD_MAP = {
    "PROD-S24ULTRA": {
        "productName": "Galaxy S24 Ultra",
        "ad_s3_key": "ads/s24.mp4",
    },
    "PROD-QN900D-TV": {
        "productName": "Samsung Neo QLED 8K TV",
        "ad_s3_key": "ads/tv.mp4",
    },
    "PROD-WW12T504DAB": {
        "productName": "Bespoke AI™ EcoBubble™ Washer",
        "ad_s3_key": "ads/wm.mp4",
    },
}

s3_client = boto3.client("s3")


def _cors_response(status_code: int, body: dict) -> dict:
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET,OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type",
        },
        "body": json.dumps(body),
    }


def lambda_handler(event, context):
    """Handle GET /products/{productId}/advertisement"""

    # Extract productId from path parameters
    path_params = event.get("pathParameters") or {}
    product_id = path_params.get("productId", "")

    print(f"Ad video request for product: {product_id}")

    # Look up the product
    product = PRODUCT_AD_MAP.get(product_id)
    if not product:
        print(f"Product not found: {product_id}")
        return _cors_response(404, {"error": "Product not found", "productId": product_id})

    ad_key = product.get("ad_s3_key")
    if not ad_key:
        print(f"No ad configured for product: {product_id}")
        return _cors_response(404, {"error": "No advertisement available", "productId": product_id})

    # Generate presigned URL
    try:
        presigned_url = s3_client.generate_presigned_url(
            "get_object",
            Params={"Bucket": S3_BUCKET, "Key": ad_key},
            ExpiresIn=PRESIGN_EXPIRY,
        )
        print(f"Presigned URL generated for {ad_key} (expires in {PRESIGN_EXPIRY}s)")

        return _cors_response(200, {
            "videoUrl": presigned_url,
            "productName": product["productName"],
            "productId": product_id,
        })

    except ClientError as e:
        print(f"S3 error generating presigned URL: {e}")
        return _cors_response(500, {"error": "Failed to generate video URL"})
