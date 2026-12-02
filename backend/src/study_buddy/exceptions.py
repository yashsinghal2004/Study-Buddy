"""Domain exception hierarchy. The API layer maps these onto HTTP status codes."""

from __future__ import annotations


class StudyBuddyError(Exception):
    """Base class for all expected, user-facing errors."""

    code = "internal_error"
    status_code = 500


class ConfigurationError(StudyBuddyError):
    code = "configuration_error"
    status_code = 500


class NotFoundError(StudyBuddyError):
    code = "not_found"
    status_code = 404


class IngestionError(StudyBuddyError):
    code = "ingestion_error"
    status_code = 422


class PayloadTooLargeError(StudyBuddyError):
    code = "payload_too_large"
    status_code = 413


class LLMError(StudyBuddyError):
    """Transient or output-format failure from the model provider (retryable)."""

    code = "llm_error"
    status_code = 502


class GenerationError(StudyBuddyError):
    """Could not produce any acceptable question after all retries."""

    code = "generation_failed"
    status_code = 502


class UnauthorizedError(StudyBuddyError):
    code = "unauthorized"
    status_code = 401


class ConflictError(StudyBuddyError):
    code = "conflict"
    status_code = 409


class GuardrailError(StudyBuddyError):
    """Input rejected by a safety policy (e.g. prompt-injection attempt)."""

    code = "guardrail_violation"
    status_code = 422
