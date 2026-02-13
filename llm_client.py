"""Unified LLM client: AWS Bedrock primary, Anthropic API fallback.

Maximizes AWS integration points while maintaining Anthropic as backup.
"""

import json
import os
import anthropic
from config import ANTHROPIC_API_KEY, AWS_REGION

# Bedrock model ID for Claude Sonnet
BEDROCK_MODEL_ID = "us.anthropic.claude-sonnet-4-5-v2-20250514"
ANTHROPIC_MODEL_ID = "claude-sonnet-4-5-20250929"


def _get_bedrock_client():
    """Create a Bedrock Runtime client if AWS credentials are available."""
    try:
        import boto3
        session = boto3.Session(region_name=AWS_REGION)
        creds = session.get_credentials()
        if creds is None:
            return None
        client = session.client("bedrock-runtime", region_name=AWS_REGION)
        # Quick validation — will fail fast if no access
        return client
    except Exception:
        return None


def _get_anthropic_client():
    """Create an Anthropic async client."""
    if not ANTHROPIC_API_KEY:
        return None
    return anthropic.AsyncAnthropic(api_key=ANTHROPIC_API_KEY)


class LLMClient:
    """Dual-provider LLM client: Bedrock primary, Anthropic fallback.

    Both providers use Claude Sonnet 4.5 for consistent behavior.
    """

    def __init__(self):
        self.bedrock_client = _get_bedrock_client()
        self.anthropic_client = _get_anthropic_client()
        self.active_provider = "none"

        if self.bedrock_client:
            self.active_provider = "bedrock"
            print("[LLM] Using AWS Bedrock (primary)")
        elif self.anthropic_client:
            self.active_provider = "anthropic"
            print("[LLM] Using Anthropic API (fallback)")
        else:
            print("[LLM] WARNING: No LLM provider configured!")

    async def create_message(
        self,
        system: str,
        messages: list[dict],
        max_tokens: int = 4096,
    ) -> str:
        """Send a message and return the text response.

        Tries Bedrock first, falls back to Anthropic on failure.
        """
        # Try Bedrock first
        if self.bedrock_client:
            try:
                return await self._bedrock_message(system, messages, max_tokens)
            except Exception as e:
                print(f"[LLM] Bedrock failed: {e}, falling back to Anthropic")

        # Fallback to Anthropic
        if self.anthropic_client:
            try:
                return await self._anthropic_message(system, messages, max_tokens)
            except Exception as e:
                raise RuntimeError(f"Both LLM providers failed. Anthropic error: {e}")

        raise RuntimeError("No LLM provider available. Configure AWS or Anthropic credentials.")

    async def stream_message(
        self,
        system: str,
        messages: list[dict],
        max_tokens: int = 4096,
    ):
        """Stream a message response, yielding text chunks.

        Tries Bedrock first, falls back to Anthropic on failure.
        """
        # Try Bedrock first
        if self.bedrock_client:
            try:
                async for chunk in self._bedrock_stream(system, messages, max_tokens):
                    yield chunk
                return
            except Exception as e:
                print(f"[LLM] Bedrock stream failed: {e}, falling back to Anthropic")

        # Fallback to Anthropic
        if self.anthropic_client:
            async for chunk in self._anthropic_stream(system, messages, max_tokens):
                yield chunk
            return

        raise RuntimeError("No LLM provider available.")

    async def _bedrock_message(self, system: str, messages: list, max_tokens: int) -> str:
        """Call Bedrock converse API (sync wrapper for MVP)."""
        import boto3

        # Bedrock converse API expects a specific format
        bedrock_messages = []
        for msg in messages:
            bedrock_messages.append({
                "role": msg["role"],
                "content": [{"text": msg["content"]}] if isinstance(msg["content"], str) else msg["content"],
            })

        response = self.bedrock_client.converse(
            modelId=BEDROCK_MODEL_ID,
            messages=bedrock_messages,
            system=[{"text": system}],
            inferenceConfig={"maxTokens": max_tokens},
        )

        return response["output"]["message"]["content"][0]["text"]

    async def _anthropic_message(self, system: str, messages: list, max_tokens: int) -> str:
        """Call Anthropic Messages API."""
        response = await self.anthropic_client.messages.create(
            model=ANTHROPIC_MODEL_ID,
            max_tokens=max_tokens,
            system=system,
            messages=messages,
        )
        return response.content[0].text

    async def _bedrock_stream(self, system: str, messages: list, max_tokens: int):
        """Stream from Bedrock converse API."""
        bedrock_messages = []
        for msg in messages:
            bedrock_messages.append({
                "role": msg["role"],
                "content": [{"text": msg["content"]}] if isinstance(msg["content"], str) else msg["content"],
            })

        response = self.bedrock_client.converse_stream(
            modelId=BEDROCK_MODEL_ID,
            messages=bedrock_messages,
            system=[{"text": system}],
            inferenceConfig={"maxTokens": max_tokens},
        )

        for event in response["stream"]:
            if "contentBlockDelta" in event:
                delta = event["contentBlockDelta"].get("delta", {})
                if "text" in delta:
                    yield delta["text"]

    async def _anthropic_stream(self, system: str, messages: list, max_tokens: int):
        """Stream from Anthropic Messages API."""
        async with self.anthropic_client.messages.stream(
            model=ANTHROPIC_MODEL_ID,
            max_tokens=max_tokens,
            system=system,
            messages=messages,
        ) as stream:
            async for text in stream.text_stream:
                yield text


# Singleton instance
_client = None


def get_llm_client() -> LLMClient:
    """Get or create the singleton LLM client."""
    global _client
    if _client is None:
        _client = LLMClient()
    return _client
