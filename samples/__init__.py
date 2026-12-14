"""Sample discovery. CrossHair reads this file with the system encoding."""

from collections.abc import Callable
from importlib import import_module
from pkgutil import iter_modules

from contractlab.models import Sample, Variant


def catalog(
    *, on_error: Callable[[str, Exception], None] | None = None
) -> dict[tuple[str, Variant], Sample]:
    """Register complete modules, raising on failure unless a handler is given."""
    registered = {}
    for module in iter_modules(__path__, prefix=f"{__name__}."):
        if module.ispkg or module.name.split(".")[-1].startswith("_"):
            continue
        pending = {}
        try:
            for sample in getattr(import_module(module.name), "SAMPLES", ()):
                key = sample.sample_id, sample.variant
                if key in registered or key in pending:
                    raise ValueError(f"Duplicate sample {key}")
                if any(not sample.accepts(args) for args in sample.manual_cases):
                    raise ValueError(f"Manual case outside domain of {key}")
                pending[key] = sample
        except Exception as error:
            if on_error is None:
                raise
            on_error(module.name, error)
        else:
            registered.update(pending)
    return registered
