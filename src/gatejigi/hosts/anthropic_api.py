"""The Claude API as a provider. The SDK is an optional install, imported only when a run starts."""

from gatejigi.agent.loop import USAGE_KEYS, Reply, ToolCall
from gatejigi.errors import GatejigiError

DEFAULT_MODEL = "claude-opus-5-5"
MAX_TOKENS = 64_000
INSTALL_HINT = "pip install 'gatejigi[api]'"
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Models whose safety refusals the API can hand to another model inside the same request.
FALLBACK_MODELS = (
    "claude-fable-5-2",
    "claude-fable-5-1",
    "claude-opus-5-5",
    "claude-opus-5",
    "claude-sonnet-5-5",
)


class AnthropicProvider:
    def __init__(self, model: str, effort: str) -> None:
        try:
            import anthropic
        except ImportError as exc:
            raise GatejigiError(f"anthropic 패키지 없음: {INSTALL_HINT}") from exc
        self._sdk = anthropic
        self._client = anthropic.Anthropic()
        self.model = model
        self.effort = effort

    def send(self, system: str, messages: list[dict], tools: list[dict]) -> Reply:
        sdk = self._sdk
        extra = {}
        if self.model in FALLBACK_MODELS:
            extra = {"betas": [FALLBACK_BETA], "fallbacks": "default"}
        try:
            with self._client.beta.messages.stream(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=system,
                messages=messages,
                tools=tools,
                cache_control={"type": "ephemeral"},
                output_config={"effort": self.effort},
                **extra,
            ) as stream:
                message = stream.get_final_message()
        except sdk.AuthenticationError as exc:
            raise GatejigiError(
                "API 인증 실패: ant auth login 으로 로그인하거나 ANTHROPIC_API_KEY 를 설정"
            ) from exc
        except sdk.PermissionDeniedError as exc:
            raise GatejigiError(f"API 권한 없음: {exc.message}") from exc
        except sdk.NotFoundError as exc:
            raise GatejigiError(f"모델을 찾을 수 없음: {self.model}") from exc
        except sdk.RateLimitError as exc:
            raise GatejigiError("API 요청 한도 초과: 잠시 뒤 다시 실행") from exc
        except sdk.BadRequestError as exc:
            raise GatejigiError(f"API 요청 오류: {exc.message}") from exc
        except sdk.APIStatusError as exc:
            raise GatejigiError(f"API 오류 {exc.status_code}: {exc.message}") from exc
        except sdk.APIConnectionError as exc:
            raise GatejigiError("API 에 연결하지 못함: 네트워크 확인") from exc
        except sdk.AnthropicError as exc:
            raise GatejigiError(f"API 호출 실패: {exc}") from exc

        texts = tuple(b.text for b in message.content if b.type == "text" and b.text)
        calls = tuple(
            ToolCall(b.id, b.name, b.input) for b in message.content if b.type == "tool_use"
        )
        usage = {key: getattr(message.usage, key, None) or 0 for key in USAGE_KEYS}
        detail = ""
        if message.stop_reason == "refusal":
            category = getattr(getattr(message, "stop_details", None), "category", None)
            detail = f"모델이 요청을 거절함 (분류: {category or '없음'})"
        return Reply(
            content=message.content,
            texts=texts,
            calls=calls,
            stop_reason=message.stop_reason or "",
            usage=usage,
            model=message.model,
            detail=detail,
        )
