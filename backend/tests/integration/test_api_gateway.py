import os

import pytest
import requests


def test_ad_video_endpoint_returns_product_data():
    api_base_url = os.environ.get("ADFORGE_API_BASE_URL")
    if not api_base_url:
        pytest.skip("ADFORGE_API_BASE_URL is only set for deployed smoke tests")

    response = requests.get(
        f"{api_base_url.rstrip('/')}/products/PROD-S24ULTRA/advertisement",
        timeout=20,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["productId"] == "PROD-S24ULTRA"
    assert body["productName"] == "Galaxy S24 Ultra"
    video_url = body.get("videoUrl")
    if not isinstance(video_url, str) or not video_url.startswith("https://"):
        pytest.fail("API did not return an HTTPS video URL")
