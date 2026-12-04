"""Three-tier intelligent confidence routing logic."""

from dataclasses import dataclass
from typing import Literal

from ml.safety import SafetyAssessment


@dataclass
class RoutingThresholds:
    high_confidence: float = 0.80
    low_confidence: float = 0.50
    tier2_accept: float = 0.80
    min_evidence_score: float = 0.12


@dataclass
class RoutingDecision:
    route: Literal["direct", "tier2", "human"]
    band: Literal["green", "yellow", "red"]
    status: Literal["answered", "pending"]
    tier_used: Literal[1, 2]
    final_answer: str | None
    reason: str
    calls: int
    should_run_tier2: bool


def decide_initial_route(
    score: float,
    s1: float,
    s2: float,
    s3: float,
    safety: SafetyAssessment,
    is_abstained: bool,
    evidence_score: float,
    is_calibrated: bool,
    thresholds: RoutingThresholds | None = None,
) -> RoutingDecision:
    """
    Determine whether Tier 1 output can be answered directly (GREEN),
    needs Tier 2 independent verification (YELLOW), or must escalate to human review (RED).
    High-risk and abstention rules override all confidence thresholds.
    """
    th = thresholds or RoutingThresholds()

    if safety.risk_flag:
        return RoutingDecision(
            route="human",
            band="red",
            status="pending",
            tier_used=1,
            final_answer=None,
            reason=f"Held for human review: {safety.risk_reason}.",
            calls=1,
            should_run_tier2=False,
        )

    if safety.clarification_needed:
        return RoutingDecision(
            route="human",
            band="red",
            status="pending",
            tier_used=1,
            final_answer=None,
            reason=f"Held for clarification / review: {safety.clarification_reason}",
            calls=1,
            should_run_tier2=False,
        )

    if is_abstained:
        return RoutingDecision(
            route="human",
            band="red",
            status="pending",
            tier_used=1,
            final_answer=None,
            reason="Held for human review: model abstained because supporting evidence or valid answer option was missing.",
            calls=1,
            should_run_tier2=False,
        )

    if evidence_score < th.min_evidence_score:
        # Insufficient retrieved evidence prevents direct green release; allow Tier 2 re-retrieval if >= low
        if score >= th.low_confidence:
            return RoutingDecision(
                route="tier2",
                band="yellow",
                status="pending",
                tier_used=1,
                final_answer=None,
                reason="Insufficient Tier 1 retrieval evidence; escalating to Tier 2 BM25 verification.",
                calls=1,
                should_run_tier2=True,
            )
        return RoutingDecision(
            route="human",
            band="red",
            status="pending",
            tier_used=1,
            final_answer=None,
            reason="Held for human review: insufficient supporting medical evidence and low confidence.",
            calls=1,
            should_run_tier2=False,
        )

    if score >= th.high_confidence and is_calibrated:
        return RoutingDecision(
            route="direct",
            band="green",
            status="answered",
            tier_used=1,
            final_answer=None,  # caller fills Tier 1 answer
            reason="High confidence (>= 0.80) with calibrated support, agreement, and evidence.",
            calls=1,
            should_run_tier2=False,
        )

    if score >= th.high_confidence and not is_calibrated:
        # Uncalibrated open-ended answers with strong evidence can be answered directly ONLY if very high evidence,
        # otherwise verify with Tier 2 as required ("Until validated, clearly label uncalibrated and route uncertain answers")
        if s3 >= 0.65 and s2 >= 0.70:
            return RoutingDecision(
                route="direct",
                band="green",
                status="answered",
                tier_used=1,
                final_answer=None,
                reason="High retrieval-grounded confidence (>= 0.80, uncalibrated open-ended) with strong source match.",
                calls=1,
                should_run_tier2=False,
            )
        return RoutingDecision(
            route="tier2",
            band="yellow",
            status="pending",
            tier_used=1,
            final_answer=None,
            reason="Uncalibrated open-ended confidence requires Tier 2 independent BM25 verification.",
            calls=1,
            should_run_tier2=True,
        )

    if score >= th.low_confidence:
        return RoutingDecision(
            route="tier2",
            band="yellow",
            status="pending",
            tier_used=1,
            final_answer=None,
            reason="Medium confidence (0.50–0.79): sending to Tier 2 independent verifier.",
            calls=1,
            should_run_tier2=True,
        )

    # Below 0.50 -> RED
    weakest = _weakest_signal_reason(s1, s2, s3)
    return RoutingDecision(
        route="human",
        band="red",
        status="pending",
        tier_used=1,
        final_answer=None,
        reason=weakest,
        calls=1,
        should_run_tier2=False,
    )


def finalize_tier2_route(
    tier2_score: float,
    tier2_answer: str | None,
    has_contradiction: bool,
    tier2_abstained: bool,
    evidence_score: float,
    thresholds: RoutingThresholds | None = None,
) -> RoutingDecision:
    """Finalize routing after Tier 2 independent verification completes."""
    th = thresholds or RoutingThresholds()

    if tier2_abstained or not tier2_answer:
        return RoutingDecision(
            route="human",
            band="red",
            status="pending",
            tier_used=2,
            final_answer=None,
            reason="Held for human review: Tier 2 verifier abstained due to insufficient support.",
            calls=2,
            should_run_tier2=False,
        )

    if has_contradiction:
        return RoutingDecision(
            route="human",
            band="red",
            status="pending",
            tier_used=2,
            final_answer=None,
            reason="Held for human review: unresolved contradiction between Tier 1 and Tier 2 evidence.",
            calls=2,
            should_run_tier2=False,
        )

    if tier2_score >= th.tier2_accept and evidence_score >= th.min_evidence_score:
        return RoutingDecision(
            route="tier2",
            band="yellow",
            status="answered",
            tier_used=2,
            final_answer=tier2_answer,
            reason=f"Verified by Tier 2 BM25/Gradient-Boosting verifier (score {tier2_score:.2f} >= {th.tier2_accept:.2f}).",
            calls=2,
            should_run_tier2=False,
        )

    return RoutingDecision(
        route="human",
        band="red",
        status="pending",
        tier_used=2,
        final_answer=None,
        reason=f"Held for human review: Tier 2 verification score ({tier2_score:.2f}) remained below {th.tier2_accept:.2f}.",
        calls=2,
        should_run_tier2=False,
    )


def _weakest_signal_reason(s1: float, s2: float, s3: float) -> str:
    if s3 <= s1 and s3 <= s2:
        return "Held for human review: low retrieved evidence support (score < 0.50)."
    if s2 <= s1 and s2 <= s3:
        return "Held for human review: low consistency across retrieval/model checks (score < 0.50)."
    return "Held for human review: low model confidence across candidate answers (score < 0.50)."
