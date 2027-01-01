"""CV document versioning and diff."""

from multiagent_os.cv.versions.diff import CvStructuralDiff, compute_structural_diff
from multiagent_os.cv.versions.service import (
    create_approved_version,
    create_edit_version,
    diff_versions,
    get_version,
    insert_version,
    link_approved_version_to_application,
)

__all__ = [
    "CvStructuralDiff",
    "compute_structural_diff",
    "create_approved_version",
    "create_edit_version",
    "diff_versions",
    "get_version",
    "insert_version",
    "link_approved_version_to_application",
]
