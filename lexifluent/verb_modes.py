"""Choose the module that defines one kind of verb exercise, by the variant its rounds are saved under.

Every module offers Options, Draft, Drafts and Grade. The locally graded ones add WRITE, AUDIT and GRADE_VERSION.
Example: `verb_modes.of("table").Options()` starts with three conjugation tables.
"""

from types import ModuleType

from lexifluent import verb_forms
from lexifluent import verb_practice
from lexifluent import verb_tables


_LOCAL = {mode.VARIANT: mode for mode in (verb_forms, verb_tables)}


def of(variant: str) -> ModuleType:
    """Take a session's variant or a target's structure, e.g. ‘question’ belongs to sentence transformations."""

    return _LOCAL.get(variant, verb_practice)
