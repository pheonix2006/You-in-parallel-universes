"""Record-replay module for LangGraph integration tests.

Record mode (--record): calls real APIs, saves responses to JSON fixtures.
    Image outputs are saved as real image files; fixture stores file paths.
Replay mode (default): loads fixtures, injects real responses into graph nodes.
    Reads image files back and reconstructs base64 data URIs.
Graph compilation, routing, and state passing always use real code.
"""

from __future__ import annotations

import base64
import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from app.services.llm_client import LLMClient as _RealLLMClient, LLMResponse, StreamChunk
from app.services.image_gen_client import ImageGenClient as _RealImageGenClient

# Prefix used to detect base64 image data URIs
_DATA_IMAGE_PREFIX = "data:image/"


def _is_data_uri(value) -> bool:
    """Check if a value is a base64 image data URI."""
    return isinstance(value, str) and value.startswith(_DATA_IMAGE_PREFIX)


def _save_image_file(data_uri: str, filepath: Path) -> None:
    """Decode a data URI and save as a real image file."""
    header, b64_data = data_uri.split(",", 1)
    # e.g. "data:image/webp;base64" -> "webp"
    fmt = header.split("/")[1].split(";")[0]
    filepath = filepath.with_suffix(f".{fmt}")
    filepath.parent.mkdir(parents=True, exist_ok=True)
    filepath.write_bytes(base64.b64decode(b64_data))


def _load_image_file(fixture_dir: Path, output_file: str) -> str:
    """Read an image file and reconstruct a base64 data URI."""
    file_path = fixture_dir / output_file
    raw = file_path.read_bytes()
    ext = file_path.suffix.lstrip(".")
    b64 = base64.b64encode(raw).decode("utf-8")
    return f"data:image/{ext};base64,{b64}"


class RecordReplay:
    """Context manager that intercepts external API calls for recording or replay.

    Usage:
        with RecordReplay(fixture_path, record_mode) as rp:
            result = await graph.ainvoke(inputs, config=...)

    In record mode: real API calls are made, responses saved to fixture_path.
    In replay mode: responses loaded from fixture_path, no real API calls.
    """

    def __init__(self, fixture_path: Path, record_mode: bool) -> None:
        self.fixture_path = fixture_path
        self.record_mode = record_mode
        self._recorded_calls: list[dict] = []
        self._patches: list = []

    def __enter__(self) -> RecordReplay:
        if self.record_mode:
            self._start_recording()
        else:
            self._start_replay()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        for p in self._patches:
            p.stop()
        if self.record_mode and exc_type is None and self._recorded_calls:
            self._save_fixture()

    # ---------------------------------------------------------------
    # Recording
    # ---------------------------------------------------------------

    def _start_recording(self) -> None:
        calls = self._recorded_calls

        class RecordingLLMClient:
            """Wraps real LLMClient, records every chat/chat_stream response."""

            def __init__(self, settings):
                self._real = _RealLLMClient(settings)

            async def chat(self, system_prompt, user_text, temperature=0.8):
                result = await self._real.chat(system_prompt, user_text, temperature)
                calls.append({
                    "node": "llm",
                    "method": "chat",
                    "output": asdict(result),
                })
                return result

            async def chat_with_vision(self, system_prompt, image_base64,
                                       image_format, user_text, temperature=0.8):
                result = await self._real.chat_with_vision(
                    system_prompt, image_base64, image_format, user_text, temperature,
                )
                calls.append({
                    "node": "llm",
                    "method": "chat_with_vision",
                    "output": asdict(result),
                })
                return result

            async def chat_stream(self, system_prompt, user_text, temperature=0.8,
                                  image_base64=None):
                """Record streaming call: collect all chunks, record final 'done' chunk."""
                reasoning_parts = []
                content_parts = ""
                async for chunk in self._real.chat_stream(
                    system_prompt, user_text, temperature, image_base64,
                ):
                    if chunk.type == "thinking":
                        reasoning_parts.append(chunk.text)
                    elif chunk.type == "done":
                        content_parts = chunk.content
                        # Record the aggregated result as a chat_stream call
                        calls.append({
                            "node": "llm",
                            "method": "chat_stream",
                            "output": {
                                "content": chunk.content,
                                "model": "recorded",
                                "prompt_tokens": chunk.usage.get("prompt_tokens", 0),
                                "completion_tokens": chunk.usage.get("completion_tokens", 0),
                                "total_tokens": chunk.usage.get("total_tokens", 0),
                                "finish_reason": "stop",
                                "reasoning": chunk.reasoning,
                            },
                        })
                    yield chunk

            @staticmethod
            def extract_json_from_content(content):
                return _RealLLMClient.extract_json_from_content(content)

        class RecordingImageGenClient:
            """Wraps real ImageGenClient, records every generate call."""

            def __init__(self, settings):
                self._real = _RealImageGenClient(settings)

            async def generate_from_text(self, prompt, size="1536*2688"):
                result = await self._real.generate_from_text(prompt, size)
                calls.append({
                    "node": "image_gen",
                    "method": "generate_from_text",
                    "output": result,
                })
                return result

            async def generate(self, prompt, image_base64,
                               image_format="jpeg", size="1024*1024"):
                result = await self._real.generate(
                    prompt, image_base64, image_format, size,
                )
                calls.append({
                    "node": "image_gen",
                    "method": "generate",
                    "output": result,
                })
                return result

        for module_path in ["app.nodes.script_node", "app.nodes.condense_node"]:
            p = patch(f"{module_path}.LLMClient", RecordingLLMClient)
            p.start()
            self._patches.append(p)

        p = patch("app.nodes.comic_node.ImageGenClient", RecordingImageGenClient)
        p.start()
        self._patches.append(p)

    # ---------------------------------------------------------------
    # Replay
    # ---------------------------------------------------------------

    def _start_replay(self) -> None:
        if not self.fixture_path.exists():
            raise FileNotFoundError(
                f"Fixture not found: {self.fixture_path}\n"
                f"Run with --record to create it."
            )

        fixture_data = json.loads(self.fixture_path.read_text(encoding="utf-8"))
        calls = fixture_data["calls"]
        fixture_dir = self.fixture_path.parent
        idx = [0]  # mutable counter via closure

        def _get_output(call: dict):
            """Load output: from file reference or inline value."""
            if call.get("output_type") == "file":
                return _load_image_file(fixture_dir, call["output_file"])
            return call["output"]

        class ReplayLLMClient:
            """Returns recorded LLMResponse objects in sequence."""

            def __init__(self, settings):
                pass

            async def chat(self, system_prompt, user_text, temperature=0.8):
                call = calls[idx[0]]
                idx[0] += 1
                return LLMResponse(**call["output"])

            async def chat_with_vision(self, system_prompt, image_base64,
                                       image_format, user_text, temperature=0.8):
                call = calls[idx[0]]
                idx[0] += 1
                return LLMResponse(**call["output"])

            async def chat_stream(self, system_prompt, user_text, temperature=0.8,
                                  image_base64=None):
                """Replay streaming call: yield a single 'done' chunk with recorded content."""
                call = calls[idx[0]]
                idx[0] += 1
                output = call["output"]
                yield StreamChunk(
                    type="done",
                    reasoning=output.get("reasoning", ""),
                    content=output["content"],
                    usage={
                        "prompt_tokens": output.get("prompt_tokens", 0),
                        "completion_tokens": output.get("completion_tokens", 0),
                        "total_tokens": output.get("total_tokens", 0),
                    },
                )

            @staticmethod
            def extract_json_from_content(content):
                return _RealLLMClient.extract_json_from_content(content)

        class ReplayImageGenClient:
            """Returns recorded images (from files) or inline data in sequence."""

            def __init__(self, settings):
                pass

            async def generate_from_text(self, prompt, size="1536*2688"):
                call = calls[idx[0]]
                idx[0] += 1
                return _get_output(call)

            async def generate(self, prompt, image_base64,
                               image_format="jpeg", size="1024*1024"):
                call = calls[idx[0]]
                idx[0] += 1
                return _get_output(call)

        for module_path in ["app.nodes.script_node", "app.nodes.condense_node"]:
            p = patch(f"{module_path}.LLMClient", ReplayLLMClient)
            p.start()
            self._patches.append(p)

        p = patch("app.nodes.comic_node.ImageGenClient", ReplayImageGenClient)
        p.start()
        self._patches.append(p)

    # ---------------------------------------------------------------
    # Fixture I/O
    # ---------------------------------------------------------------

    def _save_fixture(self) -> None:
        self.fixture_path.parent.mkdir(parents=True, exist_ok=True)
        images_dir = self.fixture_path.parent / "images"

        for i, call in enumerate(self._recorded_calls):
            output = call.get("output")
            if _is_data_uri(output):
                # Decode base64 image and save as real file
                header = output.split(",", 1)[0]
                fmt = header.split("/")[1].split(";")[0]
                filename = f"call_{i}.{fmt}"
                _save_image_file(output, images_dir / f"call_{i}")
                call["output_file"] = f"images/{filename}"
                call["output_type"] = "file"
                del call["output"]

        data = {
            "recorded_at": datetime.now().isoformat(),
            "calls": self._recorded_calls,
        }
        self.fixture_path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
