"""Replicate API 诊断脚本 — 测试新 async 轮询方式的完整流程。"""

import asyncio
import os
import time
from pathlib import Path

# 加载 .env
env_path = Path(__file__).resolve().parent.parent / ".env"
if env_path.exists():
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())

import httpx
import replicate as replicate_sdk

API_KEY = os.environ.get("REPLICATE_API_TOKEN", "")
MODEL = os.environ.get("REPLICATE_IMAGE_MODEL", "openai/gpt-image-2")
TIMEOUT = float(os.environ.get("REPLICATE_IMAGE_TIMEOUT", "300"))

POLL_INTERVAL = 2.0
TERMINAL = frozenset({"succeeded", "failed", "canceled"})


async def test_async_polling():
    """测试新的 async_create + async_get 轮询方式。"""
    print("=" * 60)
    print("Replicate Async 轮询诊断")
    print(f"  Model:   {MODEL}")
    print(f"  Timeout: {TIMEOUT}s")
    print("=" * 60)

    client = replicate_sdk.Client(
        api_token=API_KEY,
        timeout=httpx.Timeout(30.0, connect=10.0),  # 单次请求超时 30s
    )

    print("\n[1/2] 创建预测 + async 轮询...")
    t0 = time.perf_counter()
    try:
        prediction = await asyncio.wait_for(
            client.predictions.async_create(
                model=MODEL,
                input={
                    "prompt": "A cute cartoon cat wearing a tiny top hat, flat illustration, bright colors",
                    "aspect_ratio": "3:2",
                    "quality": "medium",
                },
            ),
            timeout=30.0,
        )
        print(f"  预测已创建: id={prediction.id}, status={prediction.status} ({time.perf_counter() - t0:.1f}s)")

        # 轮询
        poll_start = time.perf_counter()
        poll_count = 0
        while prediction.status not in TERMINAL:
            await asyncio.sleep(POLL_INTERVAL)
            poll_count += 1
            prediction = await client.predictions.async_get(prediction.id)
            elapsed = time.perf_counter() - poll_start
            if poll_count % 5 == 1:
                print(f"  轮询 #{poll_count}: status={prediction.status} ({elapsed:.1f}s)")

        total_time = time.perf_counter() - t0
        print(f"  完成: status={prediction.status}, 总耗时={total_time:.1f}s, 轮询 {poll_count} 次")

        if prediction.status != "succeeded":
            print(f"  FAIL: {prediction.error}")
            return False

    except Exception as exc:
        print(f"  FAIL ({time.perf_counter() - t0:.1f}s): {type(exc).__name__}: {exc}")
        return False

    # 下载
    print("\n[2/2] 下载输出图片...")
    t0 = time.perf_counter()
    try:
        output = prediction.output
        if not output:
            print("  FAIL: 无输出")
            return False

        file_output = output[0] if isinstance(output, list) else output

        if isinstance(file_output, str):
            # URL — 用 httpx 下载
            async with httpx.AsyncClient(timeout=30.0) as http:
                resp = await http.get(file_output)
                resp.raise_for_status()
                image_bytes = resp.content
                mime = resp.headers.get("content-type", "image/png")
        else:
            # FileOutput 对象
            image_bytes = await asyncio.to_thread(file_output.read)
            mime = "image/png"
        print(f"  OK: {len(image_bytes)} bytes, {mime} ({time.perf_counter() - t0:.1f}s)")
        return True
    except Exception as exc:
        print(f"  FAIL: {exc}")
        return False


if __name__ == "__main__":
    ok = asyncio.run(test_async_polling())
    print(f"\n结果: {'PASS' if ok else 'FAIL'}")
