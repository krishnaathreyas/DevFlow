import json
from unittest.mock import Mock

from botocore.exceptions import ClientError

from ad_video_function import app


def test_known_product_returns_presigned_video_url(monkeypatch):
    generate_url = Mock(return_value="https://example.test/video.mp4")
    monkeypatch.setattr(app.s3_client, "generate_presigned_url", generate_url)

    response = app.lambda_handler(
        {"pathParameters": {"productId": "PROD-S24ULTRA"}}, None
    )

    assert response["statusCode"] == 200
    body = json.loads(response["body"])
    assert body == {
        "videoUrl": "https://example.test/video.mp4",
        "productName": "Galaxy S24 Ultra",
        "productId": "PROD-S24ULTRA",
    }
    generate_url.assert_called_once_with(
        "get_object",
        Params={"Bucket": app.S3_BUCKET, "Key": "ads/s24.mp4"},
        ExpiresIn=app.PRESIGN_EXPIRY,
    )


def test_unknown_product_returns_not_found(monkeypatch):
    generate_url = Mock()
    monkeypatch.setattr(app.s3_client, "generate_presigned_url", generate_url)

    response = app.lambda_handler(
        {"pathParameters": {"productId": "UNKNOWN"}}, None
    )

    assert response["statusCode"] == 404
    assert json.loads(response["body"]) == {
        "error": "Product not found",
        "productId": "UNKNOWN",
    }
    generate_url.assert_not_called()


def test_s3_error_returns_internal_server_error(monkeypatch):
    error = ClientError(
        {"Error": {"Code": "AccessDenied", "Message": "Access denied"}},
        "GetObject",
    )
    generate_url = Mock(side_effect=error)
    monkeypatch.setattr(app.s3_client, "generate_presigned_url", generate_url)

    response = app.lambda_handler(
        {"pathParameters": {"productId": "PROD-S24ULTRA"}}, None
    )

    assert response["statusCode"] == 500
    assert json.loads(response["body"]) == {
        "error": "Failed to generate video URL"
    }
