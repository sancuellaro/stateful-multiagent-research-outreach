"""Runtime context rebuilt from agent_runs on every graph step."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from multiagent_os.agents.cv_tailoring.model import CvTailoringModel
    from multiagent_os.agents.human_approval import ApprovalBootstrap
    from multiagent_os.agents.intake_research.model import IntakeModel
    from multiagent_os.agents.intake_research.tools import ResearchToolPort
    from multiagent_os.agents.outreach.model import OutreachModel
    from multiagent_os.agents.outreach.tools import OutreachToolPort
    from multiagent_os.agents.policies import RunPolicyState
    from multiagent_os.cv.schema import EvidenceCatalog
    from multiagent_os.cv.verifier import CvVerifierJudge


@dataclass
class ResearchRunContext:
    workspace_id: uuid.UUID
    user_id: uuid.UUID
    run_id: uuid.UUID
    tool_port: ResearchToolPort | None = None
    intake_model: IntakeModel | None = None
    evidence_port: object | None = None
    role_fit_model: object | None = None
    outreach_model: OutreachModel | None = None
    outreach_tool_port: OutreachToolPort | None = None
    policy_state: RunPolicyState | None = field(default=None)
    approval_bootstrap: ApprovalBootstrap | None = None
    run_status_loader: Callable[[], Awaitable[str] | str] | None = None
    cv_tailoring_model: CvTailoringModel | None = None
    cv_verifier_judge: CvVerifierJudge | None = None
    evidence_catalog: EvidenceCatalog | None = None
    interview_prep_model: object | None = None
    knowledge_chunk_port: object | None = None
    mock_interview_evaluator: object | None = None
    mock_interview_store: object | None = None
