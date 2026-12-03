# AdVideoFunction

Returns a presigned Amazon S3 URL for a product's pre-uploaded advertisement video. This is the primary backend endpoint used by the production QR-to-advertisement workflow.

## Endpoint

```
GET /products/{productId}/advertisement
```

## Behaviour

1. Extracts `productId` from the API Gateway path parameters.
2. Looks up the product in the `PRODUCT_AD_MAP` dictionary.
3. If the product is not found, returns `404` with an error message.
4. Generates a presigned S3 URL for the product's advertisement MP4 file using `boto3`.
5. Returns the presigned URL with product metadata.

## Product Mapping

| Product ID | Product Name | S3 Key |
|-----------|-------------|--------|
| `PROD-S24ULTRA` | Galaxy S24 Ultra | `ads/s24.mp4` |
| `PROD-QN900D-TV` | Samsung Neo QLED 8K TV | `ads/tv.mp4` |
| `PROD-WW12T504DAB` | Bespoke AI™ EcoBubble™ Washer | `ads/wm.mp4` |

To add a new product, add an entry to the `PRODUCT_AD_MAP` dictionary in `app.py` and upload the corresponding MP4 to the S3 bucket.

## Configuration

| Environment Variable | Default | Description |
|---------------------|---------|-------------|
| `AD_VIDEO_BUCKET` | `adforge` | S3 bucket containing advertisement files |
| `PRESIGN_EXPIRY_SECONDS` | `3600` | Presigned URL expiry time in seconds |

## IAM Permissions

Requires `s3:GetObject` on the `adforge` bucket (provided by `S3ReadPolicy` in the SAM template).

## Response Examples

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
