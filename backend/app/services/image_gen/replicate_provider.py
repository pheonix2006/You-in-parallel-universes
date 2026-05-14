"""Replicate provider — 通用 Replicate 图像生成 (支持多模型)。"""

from __future__ import annotations

import asyncio
import base64
import json
import logging

import httpx
import replicate as replicate_sdk

from app.services.image_gen.base import (
    ImageGenApiError,
    ImageGenTimeoutError,
    ImageSize,
)

logger = logging.getLogger(__name__)

# 轮询间隔 (秒)
_POLL_INTERVAL = 2.0
# 终态集合
_TERMINAL_STATUSES = frozenset({"succeeded", "failed", "canceled"})


class ReplicateProvider:
    """基于 Replicate API 的图像生成 provider，支持多模型自动适配。

    使用 async_create + async_get 轮询替代同步 client.run()，
    避免 asyncio.to_thread 阻塞和超时不可控问题。
    """

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout: float,
        max_retries: int,
        extra_params: str = "",
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout = timeout
        self._max_retries = max_retries
        self._extra_params = self._parse_extra_params(extra_params)

        # 共享 async client (轮询用，单次请求超时 30s 即可)
        self._client = replicate_sdk.Client(
            api_token=self._api_key,
            timeout=httpx.Timeout(30.0, connect=10.0),
        )

    @staticmethod
    def _parse_extra_params(raw: str) -> dict:
        if not raw or not raw.strip():
            return {}
        try:
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise ValueError("extra_params must be a JSON object")
            return parsed
        except (json.JSONDecodeError, ValueError) as exc:
            logger.warning("replicate_image_extra_params 解析失败，已忽略: %s", exc)
            return {}

    @staticmethod
    def _convert_size(size: ImageSize) -> str:
        """ImageSize → Replicate aspect_ratio 字符串。"""
        return size.aspect_ratio

    def _build_input(self, prompt: str, size: ImageSize) -> dict:
        """构建请求参数：prompt + aspect_ratio + extra_params 合并。"""
        params: dict = {
            "prompt": prompt,
            "aspect_ratio": self._convert_size(size),
        }
        params.update(self._extra_params)
        return params

    async def generate_from_text(self, prompt: str, size: ImageSize) -> str:
        """文生图 — 返回 data:image/...;base64,... 字符串。"""
        input_params = self._build_input(prompt, size)
        logger.info("Replicate 文生图 (model=%s)", self._model)
        return await self._run(input_params)

    async def generate(
        self, prompt: str, image_base64: str, size: ImageSize
    ) -> str:
        """图生图 — 通过 input_images 传入参考图。"""
        image_url = self._ensure_data_url(image_base64)
        input_params = self._build_input(prompt, size)
        input_params["input_images"] = [image_url]
        logger.info("Replicate 图生图 (model=%s)", self._model)
        return await self._run(input_params)

    @staticmethod
    def _ensure_data_url(image_base64: str) -> str:
        if image_base64.startswith("data:image/"):
            return image_base64
        return f"data:image/jpeg;base64,{image_base64}"

    async def _run(self, input_params: dict) -> str:
        """调用 Replicate API (async 轮询) 并返回 base64 data URL。"""
        try:
            return await asyncio.wait_for(
                self._run_with_retries(input_params),
                timeout=self._timeout,
            )
        except asyncio.TimeoutError as exc:
            raise ImageGenTimeoutError(
                f"Replicate 整体超时 ({self._timeout}s)"
            ) from exc

    async def _run_with_retries(self, input_params: dict) -> str:
        """带重试的 async 轮询流程。"""
        last_exc: Exception | None = None

        for attempt in range(1, self._max_retries + 1):
            try:
                return await self._run_once(input_params)
            except ImageGenTimeoutError:
                raise
            except ImageGenApiError as exc:
                last_exc = exc
                if "429" in str(exc) and attempt < self._max_retries:
                    wait = _POLL_INTERVAL * (2 ** attempt)
                    logger.warning("Replicate 限流，%0.1f s 后重试 (%d/%d)", wait, attempt, self._max_retries)
                    await asyncio.sleep(wait)
                    continue
                raise
            except Exception as exc:
                last_exc = exc
                if attempt < self._max_retries:
                    wait = _POLL_INTERVAL * (2 ** attempt)
                    logger.warning("Replicate 异常，%0.1f s 后重试 (%d/%d): %s", wait, attempt, self._max_retries, exc)
                    await asyncio.sleep(wait)
                    continue
                raise ImageGenApiError(
                    f"Replicate 在 {self._max_retries} 次重试后仍然失败"
                ) from last_exc

        raise ImageGenApiError(
            f"Replicate 在 {self._max_retries} 次重试后仍然失败"
        ) from last_exc

    async def _run_once(self, input_params: dict) -> str:
        """单次 async 创建 + 轮询 + 下载。"""
        # 创建预测
        prediction = await self._client.predictions.async_create(
            model=self._model,
            input=input_params,
        )
        logger.info("Replicate 预测已创建: id=%s, status=%s", prediction.id, prediction.status)

        # 轮询等待完成
        poll_count = 0
        while prediction.status not in _TERMINAL_STATUSES:
            await asyncio.sleep(_POLL_INTERVAL)
            poll_count += 1
            prediction = await self._client.predictions.async_get(prediction.id)
            if poll_count % 10 == 1:  # 每 ~20s 记录一次
                logger.debug("Replicate 轮询 #%d: status=%s", poll_count, prediction.status)

        logger.info("Replicate 预测完成: id=%s, status=%s (轮询 %d 次)", prediction.id, prediction.status, poll_count)

        if prediction.status != "succeeded":
            raise ImageGenApiError(
                f"Replicate 预测失败: status={prediction.status}, error={prediction.error}"
            )

        # 下载输出图片
        output = prediction.output
        if not output:
            raise ImageGenApiError("Replicate 未返回图片")

        file_output = output[0] if isinstance(output, list) else output

        try:
            image_bytes, mime_type = await asyncio.wait_for(
                self._download_output(file_output),
                timeout=60.0,
            )
        except asyncio.TimeoutError as exc:
            raise ImageGenTimeoutError("Replicate 图片下载超时") from exc
        except Exception as exc:
            raise ImageGenApiError(f"Replicate 图片下载失败: {exc}") from exc

        b64 = base64.b64encode(image_bytes).decode("ascii")
        logger.info("Replicate 图片生成完成 (%d bytes, %s)", len(image_bytes), mime_type)
        return f"data:{mime_type};base64,{b64}"

    # 下载重试配置
    _DOWNLOAD_MAX_RETRIES = 4
    _DOWNLOAD_BACKOFF_BASE = 2.0  # 首次退避 2s, 后续 4s, 8s, 16s

    async def _download_output(self, file_output) -> tuple[bytes, str]:
        """下载输出，兼容 URL 字符串和 FileOutput 对象。带重试 + 指数退避。"""
        if isinstance(file_output, str):
            return await self._download_url_with_retry(file_output)

        # FileOutput 对象 (有 .read() 方法)
        return await self._download_fileoutput_with_retry(file_output)

    async def _download_url_with_retry(self, url: str) -> tuple[bytes, str]:
        """URL 下载：带重试 + 指数退避，适配 VPN 不稳定网络。"""
        last_exc: Exception | None = None
        for attempt in range(1, self._DOWNLOAD_MAX_RETRIES + 1):
            try:
                async with httpx.AsyncClient(
                    timeout=httpx.Timeout(30.0, connect=15.0),
                    follow_redirects=True,
                ) as http:
                    resp = await http.get(url)
                    resp.raise_for_status()
                    mime = resp.headers.get("content-type", "image/png")
                    return resp.content, mime.split(";")[0].strip()
            except (httpx.ConnectError, httpx.ReadError, httpx.WriteError,
                    httpx.PoolTimeout, httpx.ConnectTimeout, httpx.ReadTimeout) as exc:
                last_exc = exc
            except httpx.HTTPStatusError as exc:
                # 5xx 可重试，4xx 不重试
                if exc.response.status_code < 500:
                    raise
                last_exc = exc
            except OSError as exc:
                last_exc = exc

            if attempt < self._DOWNLOAD_MAX_RETRIES:
                wait = self._DOWNLOAD_BACKOFF_BASE * (2 ** (attempt - 1))
                logger.warning(
                    "Replicate 图片下载失败 (attempt %d/%d), %.1fs 后重试: %s",
                    attempt, self._DOWNLOAD_MAX_RETRIES, wait, last_exc,
                )
                await asyncio.sleep(wait)

        raise ImageGenApiError(
            f"Replicate 图片下载在 {self._DOWNLOAD_MAX_RETRIES} 次重试后失败"
        ) from last_exc

    async def _download_fileoutput_with_retry(self, file_output) -> tuple[bytes, str]:
        """FileOutput 对象下载：带重试 + 指数退避。"""
        last_exc: Exception | None = None
        for attempt in range(1, self._DOWNLOAD_MAX_RETRIES + 1):
            try:
                image_bytes = await asyncio.to_thread(file_output.read)
                return image_bytes, "image/png"
            except (OSError, ConnectionError) as exc:
                last_exc = exc
                if attempt < self._DOWNLOAD_MAX_RETRIES:
                    wait = self._DOWNLOAD_BACKOFF_BASE * (2 ** (attempt - 1))
                    logger.warning(
                        "Replicate FileOutput 读取失败 (attempt %d/%d), %.1fs 后重试: %s",
                        attempt, self._DOWNLOAD_MAX_RETRIES, wait, exc,
                    )
                    await asyncio.sleep(wait)

        raise ImageGenApiError(
            f"Replicate FileOutput 读取在 {self._DOWNLOAD_MAX_RETRIES} 次重试后失败"
        ) from last_exc
