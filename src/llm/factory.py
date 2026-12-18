# Factory version: F-NEW-v1.0 (2026-11-08)
import logging
import os
from functools import lru_cache
from typing import Any

from langchain_ollama import ChatOllama, OllamaEmbeddings
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from src.app.settings import Settings, get_settings

_logger = logging.getLogger(__name__)


@lru_cache(maxsize=4)
# F-NEW: Ergebnis wird gecacht – spart HTTP-Roundtrip bei mehreren Agents im selben Lauf
def resolve_google_model(requested_model: str | None, api_key: str | None) -> str:
    """Resolve an active Google Gemini model for generateContent."""
    preferred_models = ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-2.5-flash"]

    if api_key:
        try:
            import httpx
            resp = httpx.get(
                f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}",
                timeout=4.0,
            )
            if resp.status_code == 200:
                available = [
                    m["name"].replace("models/", "")
                    for m in resp.json().get("models", [])
                    if "generateContent" in m.get("supportedGenerationMethods", [])
                ]
                if requested_model and requested_model in available:
                    return requested_model
                for candidate in preferred_models:
                    if candidate in available:
                        return candidate
                flash_candidates = [m for m in available if "flash" in m]
                if flash_candidates:
                    return flash_candidates[0]
                if available:
                    return available[0]
        except Exception:
            pass

    if requested_model and requested_model not in ("qwen3:4b", "gemini-1.5-flash"):
        return requested_model

    return "gemini-3.8-flash"


@lru_cache(maxsize=1)
def _get_shared_google_rate_limiter() -> Any:
    """Return a single process-wide thread-safe rate limiter so parallel fan-out threads never burst 429 on Free-Tier keys."""
    from langchain_core.rate_limiters import InMemoryRateLimiter

    return InMemoryRateLimiter(
        requests_per_second=0.25,
        check_every_n_seconds=0.1,
        max_bucket_size=1,
    )


def get_chat_model(
    settings: Settings | None = None,
    *,
    reasoning: bool | None = None,
    json_mode: bool = False,
    role: str | None = None,
) -> Any:
    """Return the configured LangChain chat-model abstraction.

    Team agents should depend on this factory (or an evolved equivalent), not
    directly on Ollama or ICC-specific code.
    Optional JSON/reasoning controls apply to Ollama; defaults are preserved.
    Models that require thinking may not honour reasoning=False.
    OpenAI-compatible endpoints keep their existing request contract.
    """
    settings = settings or get_settings()

    if settings.llm_provider == "ollama":
        planner_model = os.getenv("LLM_PLANNER_MODEL") or settings.llm_planner_model
        worker_model = os.getenv("LLM_WORKER_MODEL") or settings.llm_worker_model
        security_model = os.getenv("LLM_SECURITY_MODEL") or settings.llm_security_model
        reviewer_model = os.getenv("LLM_REVIEWER_MODEL") or settings.llm_reviewer_model

        default_ctx = int(os.getenv("LLM_NUM_CTX") or settings.llm_num_ctx)
        planner_ctx = int(os.getenv("LLM_PLANNER_NUM_CTX") or settings.llm_planner_num_ctx or default_ctx)
        worker_ctx = int(os.getenv("LLM_WORKER_NUM_CTX") or settings.llm_worker_num_ctx or default_ctx)
        reviewer_ctx = int(
            os.getenv("LLM_REVIEWER_NUM_CTX")
            or settings.llm_reviewer_num_ctx
            or os.getenv("LLM_WORKER_NUM_CTX")
            or settings.llm_worker_num_ctx
            or default_ctx
        )
        security_ctx = int(
            os.getenv("LLM_SECURITY_NUM_CTX")
            or settings.llm_security_num_ctx
            or reviewer_ctx
        )

        default_predict = int(os.getenv("LLM_MAX_OUTPUT_TOKENS") or settings.llm_max_output_tokens)
        planner_predict = int(
            os.getenv("LLM_PLANNER_MAX_OUTPUT_TOKENS")
            or settings.llm_planner_max_output_tokens
            or default_predict
        )
        worker_predict = int(
            os.getenv("LLM_WORKER_MAX_OUTPUT_TOKENS")
            or settings.llm_worker_max_output_tokens
            or default_predict
        )
        reviewer_predict = int(
            os.getenv("LLM_REVIEWER_MAX_OUTPUT_TOKENS")
            or settings.llm_reviewer_max_output_tokens
            or default_predict
        )
        security_predict = int(
            os.getenv("LLM_SECURITY_MAX_OUTPUT_TOKENS")
            or settings.llm_security_max_output_tokens
            or reviewer_predict
        )

        if role == "worker":
            model_name = worker_model or settings.llm_model
            num_ctx = worker_ctx
            num_predict = worker_predict
        elif role == "security":
            model_name = security_model or reviewer_model or worker_model or settings.llm_model
            num_ctx = security_ctx
            num_predict = security_predict
        elif role == "reviewer":
            model_name = reviewer_model or worker_model or settings.llm_model
            num_ctx = reviewer_ctx
            num_predict = reviewer_predict
        elif planner_model:
            model_name = planner_model
            num_ctx = planner_ctx
            num_predict = planner_predict
        else:
            model_name = settings.llm_model
            num_ctx = default_ctx
            num_predict = default_predict

        return ChatOllama(
            model=model_name,
            base_url=settings.llm_base_url,
            temperature=settings.llm_temperature,
            client_kwargs={"timeout": settings.llm_timeout_seconds},
            num_ctx=num_ctx,
            num_predict=num_predict,
            keep_alive=os.getenv("OLLAMA_KEEP_ALIVE") or settings.ollama_keep_alive,
            reasoning=False if json_mode and reasoning is None else reasoning,
            format="json" if json_mode else None,
        )

    if settings.llm_provider == "openai_compatible":
        # Many self-hosted OpenAI-compatible services support Chat Completions
        # but not the OpenAI Responses API. Keep the starter on the common path.
        return ChatOpenAI(
            model=settings.llm_model,
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key or "not-required",
            temperature=settings.llm_temperature,
            timeout=settings.llm_timeout_seconds,
            max_tokens=settings.llm_max_output_tokens,
            max_retries=0,
            stream_usage=False,
            use_responses_api=False,
        )

    if settings.llm_provider == "google":
        from langchain_google_genai import ChatGoogleGenerativeAI

        # API-Key aus settings oder Umgebung auflösen
        api_key = (
            settings.llm_api_key
            or os.getenv("GEMINI_API_KEY")
            or os.getenv("GOOGLE_API_KEY")
            or os.getenv("LLM_API_KEY")
            or os.getenv("AI_STUDIO_API_KEY")
            or None
        )
        if not api_key:
            raise ValueError(
                "Google Gemini API-Key fehlt! Bitte setze GEMINI_API_KEY, GOOGLE_API_KEY oder LLM_API_KEY "
                "in der .env-Datei oder als GitHub Repository Secret."
            )

        # Sicherstellen, dass auch der Prozess-Umgebungskontext gesetzt ist
        if "GOOGLE_API_KEY" not in os.environ and api_key:
            os.environ["GOOGLE_API_KEY"] = api_key
        if "GEMINI_API_KEY" not in os.environ and api_key:
            os.environ["GEMINI_API_KEY"] = api_key

        model_name = resolve_google_model(settings.llm_model, api_key)
        _logger.info("[factory] Google Gemini model resolved: %s (cached=%s)", model_name, resolve_google_model.cache_info().currsize > 0 if hasattr(resolve_google_model, 'cache_info') else False)
        print(f"🔧 [F-NEW] Google Gemini Modell aufgelöst: '{model_name}'", flush=True)

        # Gemeinsamer Thread-sicherer Rate-Limiter (max 15 RPM fuer Free-API, schuetzt auch parallele Fan-Out-Threads)
        rate_limiter = _get_shared_google_rate_limiter()
        google_kwargs: dict[str, Any] = {
            "model": model_name,
            "rate_limiter": rate_limiter,
            "temperature": settings.llm_temperature,
            "timeout": settings.llm_timeout_seconds,
            "max_output_tokens": settings.llm_max_output_tokens,
            "max_retries": 2,
            "api_key": api_key,
        }
        if json_mode:
            google_kwargs["response_mime_type"] = "application/json"
        return ChatGoogleGenerativeAI(**google_kwargs)

    raise ValueError(f"Unsupported LLM provider: {settings.llm_provider}")


def get_embeddings(settings: Settings | None = None) -> Any:
    """Return the configured embedding-model abstraction for later RAG work."""
    settings = settings or get_settings()

    if settings.embedding_provider == "ollama":
        return OllamaEmbeddings(
            model=settings.embedding_model,
            base_url=settings.embedding_base_url,
        )

    if settings.embedding_provider == "openai_compatible":
        return OpenAIEmbeddings(
            model=settings.embedding_model,
            base_url=settings.embedding_base_url,
            api_key=settings.embedding_api_key or "not-required",
        )

    if settings.embedding_provider == "google":
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        api_key = (
            settings.embedding_api_key
            or settings.llm_api_key
            or os.getenv("GEMINI_API_KEY")
            or os.getenv("GOOGLE_API_KEY")
            or os.getenv("LLM_API_KEY")
            or None
        )
        return GoogleGenerativeAIEmbeddings(
            model="models/embedding-001",
            google_api_key=api_key,
        )

    raise ValueError(
        f"Unsupported embedding provider: {settings.embedding_provider}"
    )
