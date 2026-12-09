"""Gemini-backed high-level intent analysis for AccessBridge."""

from typing import Optional

from backend.llm.provider import LLMProvider
from backend.models.schemas import AccessibilityProfile, IntakeResult

_ALLOWED_GOALS = frozenset({
    "form_entry", "form_submission", "preference_update",
    "navigation", "help", "cancel", "unknown",
})
_ALLOWED_URGENCY = frozenset({"normal", "high", "critical"})


class IntakeAgent:
    def __init__(self, llm_provider: Optional[LLMProvider] = None, tracer=None):
        self.llm_provider = llm_provider or LLMProvider()
        self.tracer = tracer

    async def process(
        self,
        user_message: str,
        current_profile: AccessibilityProfile,
    ) -> IntakeResult:
        result = await self.llm_provider.analyze_user_intent(user_message)
        if not isinstance(result, dict):
            result = {}

        raw_goal = str(result.get("goal", "unknown")).strip().lower()
        goal = raw_goal if raw_goal in _ALLOWED_GOALS else "unknown"

        raw_urgency = str(result.get("urgency", "normal")).strip().lower()
        urgency = raw_urgency if raw_urgency in _ALLOWED_URGENCY else "normal"

        try:
            conf = float(result.get("intent_confidence", 0.0))
            if conf != conf:  # NaN guard
                conf = 0.0
        except (TypeError, ValueError):
            conf = 0.0
        conf = max(0.0, min(1.0, conf))

        raw_ambiguities = result.get("ambiguities", [])
        if not isinstance(raw_ambiguities, list):
            raw_ambiguities = [str(raw_ambiguities)] if raw_ambiguities else []
        ambiguities = [str(a) for a in raw_ambiguities if a]

        intake = IntakeResult(
            goal=goal,
            intent_confidence=conf,
            accessibility_mode=str(
                result.get("accessibility_mode") or current_profile.interaction
            ),
            ambiguities=ambiguities,
            urgency=urgency,
            raw_intent=user_message,
        )

        if self.tracer:
            self.tracer.log(
                agent_name="IntakeAgent",
                agent_input={"user_message": user_message},
                agent_output={
                    **intake.model_dump(),
                    "source": result.get("source", "gemini"),
                },
                confidence=intake.intent_confidence,
                notes=f"Intent source={result.get('source', 'gemini')}; goal={intake.goal}",
            )

        return intake
