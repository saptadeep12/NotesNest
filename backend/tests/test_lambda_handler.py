import asyncio
import json

from app.lambda_handler import handler


def test_lambda_handler_accepts_http_api_v2_health_event():
    event = {
        "version": "2.0",
        "routeKey": "GET /api/v1/health",
        "rawPath": "/api/v1/health",
        "rawQueryString": "",
        "headers": {
            "accept": "application/json",
            "host": "example.execute-api.ap-southeast-1.amazonaws.com",
            "origin": "http://localhost:3000",
            "x-forwarded-proto": "https",
        },
        "requestContext": {
            "accountId": "123456789012",
            "apiId": "example",
            "domainName": "example.execute-api.ap-southeast-1.amazonaws.com",
            "domainPrefix": "example",
            "http": {
                "method": "GET",
                "path": "/api/v1/health",
                "protocol": "HTTP/1.1",
                "sourceIp": "127.0.0.1",
                "userAgent": "test",
            },
            "requestId": "test-request",
            "routeKey": "GET /api/v1/health",
            "stage": "$default",
            "time": "25/Nov/2026:00:00:00 +0000",
            "timeEpoch": 1795564800000,
        },
        "isBase64Encoded": False,
    }

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        response = handler(event, None)
    finally:
        loop.close()
        asyncio.set_event_loop(None)

    assert response["statusCode"] == 200
    assert json.loads(response["body"]) == {"status": "ok"}
    assert response["headers"]["access-control-allow-origin"] == "http://localhost:3000"
    assert "cache-control" not in response["headers"]
