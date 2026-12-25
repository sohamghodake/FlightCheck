"""Provider adapters (plan §14): raw HTTP over httpx2, synchronous, capability-aware.

Imports only ``flightcheck.core`` (docs/ARCHITECTURE.md §3): never the OpenAI SDK, the mock,
the scanner or the runtime (ADR-003).
"""

from flightcheck.providers.base import (
    ChatRequest,
    FinishState,
    ModelInfo,
    NormalizedResponse,
    ProviderAdapter,
    RawResponse,
    ResponsesRequest,
    StreamEvent,
    ToolCall,
    Usage,
)
from flightcheck.providers.capabilities import (
    GROQ_PROFILE,
    Capability,
    CapabilityEntry,
    CapabilityProfile,
    SupportLevel,
    generic_profile,
    groq_profile,
)
from flightcheck.providers.groq import GroqAdapter
from flightcheck.providers.registry import build_adapter

__all__ = [
    "GROQ_PROFILE",
    "Capability",
    "CapabilityEntry",
    "CapabilityProfile",
    "ChatRequest",
    "FinishState",
    "GroqAdapter",
    "ModelInfo",
    "NormalizedResponse",
    "ProviderAdapter",
    "RawResponse",
    "ResponsesRequest",
    "StreamEvent",
    "SupportLevel",
    "ToolCall",
    "Usage",
    "build_adapter",
    "generic_profile",
    "groq_profile",
]
