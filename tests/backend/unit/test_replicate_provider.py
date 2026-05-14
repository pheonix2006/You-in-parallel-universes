"""Tests for ReplicateProvider — 通用 Replicate 图像生成。"""

from __future__ import annotations

import base64
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.image_gen.base import ImageGenApiError, ImageGenTimeoutError, ImageSize
from app.services.image_gen.replicate_provider import ReplicateProvider


def _make_provider(**overrides) -> ReplicateProvider:
    defaults = dict(
        api_key="r8_test_token",
        model="google/imagen-4",
        timeout=5.0,
        max_retries=3,
        extra_params="",
    )
    defaults.update(overrides)
    return ReplicateProvider(**defaults)


def _fake_file_output(content: bytes = b"\x89PNG\r\n") -> MagicMock:
    fo = MagicMock()
    fo.read.return_value = content
    fo.url = "https://replicate.delivery/output/test.png"
    return fo


def _mock_succeeded_prediction(output):
    """返回 (prediction mock, transition coroutine factory)。"""
    pred = MagicMock()
    pred.id = "test-pred-123"
    pred.status = "starting"
    pred.output = output
    pred.error = None

    async def transition(*args, **kwargs):
        pred.status = "succeeded"
        return pred

    return pred, transition


def _mock_client(*, create_return=None, create_side_effect=None,
                 get_return=None, get_side_effect=None) -> MagicMock:
    """创建 mock client with async_create / async_get。"""
    client = MagicMock()
    if create_side_effect is not None:
        client.predictions.async_create = AsyncMock(side_effect=create_side_effect)
    else:
        client.predictions.async_create = AsyncMock(return_value=create_return)
    if get_side_effect is not None:
        client.predictions.async_get = AsyncMock(side_effect=get_side_effect)
    else:
        client.predictions.async_get = AsyncMock(return_value=get_return)
    return client


# ---------------------------------------------------------------------------
# _ensure_data_url
# ---------------------------------------------------------------------------

class TestEnsureDataUrl:

    def test_with_prefix(self) -> None:
        assert ReplicateProvider._ensure_data_url(
            "data:image/png;base64,abc"
        ) == "data:image/png;base64,abc"

    def test_without_prefix(self) -> None:
        assert ReplicateProvider._ensure_data_url(
            "abc123"
        ) == "data:image/jpeg;base64,abc123"


# ---------------------------------------------------------------------------
# _parse_extra_params
# ---------------------------------------------------------------------------

class TestParseExtraParams:

    def test_empty_string(self) -> None:
        assert ReplicateProvider._parse_extra_params("") == {}

    def test_valid_json(self) -> None:
        result = ReplicateProvider._parse_extra_params('{"quality":"auto","moderation":"auto"}')
        assert result == {"quality": "auto", "moderation": "auto"}

    def test_invalid_json_returns_empty(self) -> None:
        assert ReplicateProvider._parse_extra_params("not json") == {}

    def test_non_dict_json_returns_empty(self) -> None:
        assert ReplicateProvider._parse_extra_params("[1,2,3]") == {}


# ---------------------------------------------------------------------------
# _convert_size
# ---------------------------------------------------------------------------

class TestConvertSize:

    def test_16_9(self) -> None:
        assert ReplicateProvider._convert_size(ImageSize(2688, 1536)) == "16:9"

    def test_9_16(self) -> None:
        assert ReplicateProvider._convert_size(ImageSize(1536, 2688)) == "9:16"

    def test_1_1(self) -> None:
        assert ReplicateProvider._convert_size(ImageSize(1024, 1024)) == "1:1"

    def test_3_2(self) -> None:
        assert ReplicateProvider._convert_size(ImageSize(1536, 1024)) == "3:2"


# ---------------------------------------------------------------------------
# _build_input
# ---------------------------------------------------------------------------

class TestBuildInput:

    def test_only_prompt_and_aspect_ratio(self) -> None:
        p = _make_provider()
        params = p._build_input("draw a cat", ImageSize(2688, 1536))
        assert params == {
            "prompt": "draw a cat",
            "aspect_ratio": "16:9",
        }

    def test_extra_params_merged(self) -> None:
        p = _make_provider(
            extra_params='{"quality":"high","output_format":"webp","number_of_images":1}'
        )
        params = p._build_input("test", ImageSize(1024, 1024))
        assert params["quality"] == "high"
        assert params["output_format"] == "webp"
        assert params["number_of_images"] == 1
        assert params["prompt"] == "test"
        assert params["aspect_ratio"] == "1:1"

    def test_extra_params_can_override_aspect_ratio(self) -> None:
        p = _make_provider(extra_params='{"aspect_ratio":"3:2"}')
        params = p._build_input("test", ImageSize(1024, 1024))
        assert params["aspect_ratio"] == "3:2"


# ---------------------------------------------------------------------------
# generate_from_text
# ---------------------------------------------------------------------------

class TestGenerateFromText:

    @pytest.mark.asyncio
    async def test_success_list_file_output(self) -> None:
        p = _make_provider()
        image_bytes = b"\x89PNG_test_image"
        expected_b64 = base64.b64encode(image_bytes).decode("ascii")

        pred, transition = _mock_succeeded_prediction([_fake_file_output(image_bytes)])
        p._client = _mock_client(create_return=pred, get_side_effect=transition)

        result = await p.generate_from_text("draw a comic", ImageSize(2688, 1536))
        assert result == f"data:image/png;base64,{expected_b64}"

    @pytest.mark.asyncio
    async def test_success_list_url_output(self) -> None:
        """GPT-Image-2 返回 URL 字符串而非 FileOutput。"""
        p = _make_provider()
        image_bytes = b"\x89PNG_from_url"

        pred, transition = _mock_succeeded_prediction(
            ["https://replicate.delivery/output/test.webp"]
        )
        p._client = _mock_client(create_return=pred, get_side_effect=transition)

        mock_response = MagicMock()
        mock_response.content = image_bytes
        mock_response.headers = {"content-type": "image/webp"}
        mock_response.raise_for_status = MagicMock()

        with patch("httpx.AsyncClient") as mock_httpx_cls:
            mock_http_instance = AsyncMock()
            mock_http_instance.get = AsyncMock(return_value=mock_response)
            mock_http_instance.__aenter__ = AsyncMock(return_value=mock_http_instance)
            mock_http_instance.__aexit__ = AsyncMock(return_value=None)
            mock_httpx_cls.return_value = mock_http_instance

            result = await p.generate_from_text("draw", ImageSize(1024, 1024))

        expected_b64 = base64.b64encode(image_bytes).decode("ascii")
        assert result == f"data:image/webp;base64,{expected_b64}"

    @pytest.mark.asyncio
    async def test_success_single_output(self) -> None:
        p = _make_provider()
        image_bytes = b"\x89PNG_single"
        expected_b64 = base64.b64encode(image_bytes).decode("ascii")

        pred, transition = _mock_succeeded_prediction(_fake_file_output(image_bytes))
        p._client = _mock_client(create_return=pred, get_side_effect=transition)

        result = await p.generate_from_text("draw", ImageSize(1024, 1024))
        assert result == f"data:image/png;base64,{expected_b64}"

    @pytest.mark.asyncio
    async def test_empty_output_raises(self) -> None:
        p = _make_provider()
        pred, transition = _mock_succeeded_prediction([])
        p._client = _mock_client(create_return=pred, get_side_effect=transition)

        with pytest.raises(ImageGenApiError, match="未返回图片"):
            await p.generate_from_text("test", ImageSize(1024, 1024))

    @pytest.mark.asyncio
    async def test_none_output_raises(self) -> None:
        p = _make_provider()
        pred, transition = _mock_succeeded_prediction(None)
        p._client = _mock_client(create_return=pred, get_side_effect=transition)

        with pytest.raises(ImageGenApiError, match="未返回图片"):
            await p.generate_from_text("test", ImageSize(1024, 1024))

    @pytest.mark.asyncio
    async def test_api_error_raises(self) -> None:
        p = _make_provider(max_retries=1)
        p._client = _mock_client(create_side_effect=RuntimeError("model not found"))

        with pytest.raises(ImageGenApiError, match="仍然失败"):
            await p.generate_from_text("test", ImageSize(1024, 1024))

    @pytest.mark.asyncio
    async def test_download_error_raises(self) -> None:
        p = _make_provider(timeout=30.0)
        fo = _fake_file_output()
        fo.read.side_effect = IOError("connection reset")

        pred, transition = _mock_succeeded_prediction([fo])
        p._client = _mock_client(create_return=pred, get_side_effect=transition)

        with patch("asyncio.sleep", new_callable=AsyncMock):
            with pytest.raises(ImageGenApiError, match="下载.*失败"):
                await p.generate_from_text("test", ImageSize(1024, 1024))

    @pytest.mark.asyncio
    async def test_prediction_failed_status(self) -> None:
        p = _make_provider()
        pred = MagicMock()
        pred.id = "test-fail"
        pred.status = "starting"
        pred.error = "GPU OOM"

        async def transition_to_failed(*args, **kwargs):
            pred.status = "failed"
            return pred

        p._client = _mock_client(create_return=pred, get_side_effect=transition_to_failed)

        with pytest.raises(ImageGenApiError, match="预测失败"):
            await p.generate_from_text("test", ImageSize(1024, 1024))


# ---------------------------------------------------------------------------
# generate (image-to-image)
# ---------------------------------------------------------------------------

class TestGenerate:

    @pytest.mark.asyncio
    async def test_success_with_image(self) -> None:
        p = _make_provider()
        image_bytes = b"\x89PNG_edited"
        expected_b64 = base64.b64encode(image_bytes).decode("ascii")

        pred, transition = _mock_succeeded_prediction([_fake_file_output(image_bytes)])
        mock_create = AsyncMock(return_value=pred)
        p._client = _mock_client(create_return=pred, get_side_effect=transition)
        # 用独立的 mock_create 追踪调用参数
        p._client.predictions.async_create = mock_create

        result = await p.generate(
            "edit this", "data:image/jpeg;base64,abc123", ImageSize(2688, 1536)
        )

        assert result == f"data:image/png;base64,{expected_b64}"
        create_call_input = mock_create.call_args[1]["input"]
        assert create_call_input["input_images"] == ["data:image/jpeg;base64,abc123"]
        assert create_call_input["prompt"] == "edit this"

    @pytest.mark.asyncio
    async def test_raw_base64_gets_prefix(self) -> None:
        p = _make_provider()
        pred, transition = _mock_succeeded_prediction([_fake_file_output()])
        mock_create = AsyncMock(return_value=pred)
        p._client = _mock_client(create_return=pred, get_side_effect=transition)
        p._client.predictions.async_create = mock_create

        await p.generate("edit", "raw_b64", ImageSize(1024, 1024))

        create_call_input = mock_create.call_args[1]["input"]
        assert create_call_input["input_images"] == ["data:image/jpeg;base64,raw_b64"]


# ---------------------------------------------------------------------------
# Timeout
# ---------------------------------------------------------------------------

class TestTimeout:

    @pytest.mark.asyncio
    async def test_timeout_raises(self) -> None:
        p = _make_provider(timeout=0.01, max_retries=1)

        async def slow_create(**kwargs):
            import asyncio
            await asyncio.sleep(10)
            return MagicMock()

        p._client = _mock_client(create_side_effect=slow_create)

        with pytest.raises(ImageGenTimeoutError, match="超时"):
            await p.generate_from_text("test", ImageSize(1024, 1024))


# ---------------------------------------------------------------------------
# Retry
# ---------------------------------------------------------------------------

class TestRetry:

    @pytest.mark.asyncio
    async def test_retry_on_transient_error(self) -> None:
        p = _make_provider(timeout=10.0, max_retries=2)

        call_count = 0

        async def flaky_create(**kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise RuntimeError("transient error")
            pred, _ = _mock_succeeded_prediction([_fake_file_output(b"\x89PNG_retry")])
            return pred

        pred2, transition2 = _mock_succeeded_prediction([_fake_file_output(b"\x89PNG_retry")])
        p._client = _mock_client(create_side_effect=flaky_create, get_side_effect=transition2)

        result = await p.generate_from_text("test", ImageSize(1024, 1024))
        assert call_count == 2
        assert result.startswith("data:image/png;base64,")
