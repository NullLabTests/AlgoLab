"""Domain errors for the adaptive-skills subsystem."""

from __future__ import annotations


class AdaptiveSkillError(RuntimeError):
    """Base class for adaptive-skills failures."""


class SkillSchemaError(AdaptiveSkillError, ValueError):
    """A skill representation failed strict schema validation."""


class InvalidTransitionError(AdaptiveSkillError, ValueError):
    """A requested lifecycle transition is not allowed."""


class ImmutableVersionError(AdaptiveSkillError, ValueError):
    """An attempt was made to overwrite an existing skill version."""


class SkillNotFoundError(AdaptiveSkillError, KeyError):
    """The requested skill/version does not exist."""


class DependencyCycleError(AdaptiveSkillError, ValueError):
    """A dependency or composition graph contains a cycle."""


class CompositionLimitError(AdaptiveSkillError, ValueError):
    """Composition exceeded bounded depth/size limits."""


class CircularValidationError(AdaptiveSkillError, ValueError):
    """Validation reused generation evidence or was not independent."""


class LeakageError(AdaptiveSkillError, ValueError):
    """A generation/validation/retrieval operation received holdout data."""


class ProvenanceIntegrityError(AdaptiveSkillError):
    """An append-only hash chain failed verification."""


class BudgetViolationError(AdaptiveSkillError, ValueError):
    """An evaluation exceeded or violated its declared budget."""
