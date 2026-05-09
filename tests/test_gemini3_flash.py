"""Test: google/gemini-3-flash-preview via OpenRouter API."""

import asyncio
import os
import sys
import time

import httpx
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

API_KEY = os.getenv("OPENROUTER_IMAGE_APIKEY") or os.getenv("OPENAI_API_KEY")
BASE_URL = os.getenv("OPENROUTER_IMAGE_BASE_URL", "https://openrouter.ai/api/v1")
MODEL = "google/gemini-3-flash-preview"


async def test_simple_chat():
    """Basic chat completion test."""
    url = f"{BASE_URL}/chat/completions"
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "user", "content": "Say 'Hello, I am Gemini 3 Flash!' and nothing else."},
        ],
        "max_tokens": 100,
    }

    print(f"Testing model: {MODEL}")
    print(f"Endpoint: {url}")
    print(f"Sending request...")

    start = time.time()
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(url, json=payload, headers=headers)
    elapsed = time.time() - start

    print(f"Status: {resp.status_code} ({elapsed:.1f}s)")

    if resp.status_code != 200:
        print(f"ERROR: {resp.text}")
        return False

    data = resp.json()
    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
    print(f"Response: {content}")
    print(f"Model used: {data.get('model', 'N/A')}")
    print("SUCCESS")
    return True


async def test_vision_chat():
    """Test multimodal (text only, verify model accepts messages format)."""
    url = f"{BASE_URL}/chat/completions"
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": MODEL,
        "messages": [
            {
                "role": "system",
                "content": "You are a creative slang generator.",
            },
            {
                "role": "user",
                "content": "Generate one funny Chinese internet slang with explanation. Reply in JSON: {\"slang\": \"...\", \"explanation\": \"...\"}",
            },
        ],
        "max_tokens": 300,
    }

    print(f"\n--- Vision/Slang format test ---")
    start = time.time()
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(url, json=payload, headers=headers)
    elapsed = time.time() - start

    print(f"Status: {resp.status_code} ({elapsed:.1f}s)")

    if resp.status_code != 200:
        print(f"ERROR: {resp.text}")
        return False

    data = resp.json()
    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
    print(f"Response: {content}")
    print("SUCCESS")
    return True


async def main():
    if not API_KEY:
        print("ERROR: No API key found in .env")
        sys.exit(1)

    r1 = await test_simple_chat()
    r2 = await test_vision_chat()

    if r1 and r2:
        print("\n=== ALL TESTS PASSED ===")
    else:
        print("\n=== SOME TESTS FAILED ===")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
