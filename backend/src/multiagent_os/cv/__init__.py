"""Curated profile and outreach context documents (workspace-scoped)."""

from multiagent_os.cv.base_cv import build_base_cv
from multiagent_os.cv.context import CvBuildContext
from multiagent_os.cv.schema import Claim, CVDocument, CvHeader, EvidenceRecord

__all__ = [
    "CVDocument",
    "Claim",
    "CvBuildContext",
    "CvHeader",
    "EvidenceRecord",
    "build_base_cv",
]
