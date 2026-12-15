"""Sample discovery. CrossHair reads this file with the system encoding."""

from importlib import import_module
from pkgutil import iter_modules

from contractlab.models import Sample, Variant


def catalog() -> dict[tuple[str, Variant], Sample]:
    registered = {}
    for module in iter_modules(__path__, prefix=f"{__name__}."):
        if module.ispkg or module.name.split(".")[-1].startswith("_"):
            continue
        for sample in getattr(import_module(module.name), "SAMPLES", ()):
            key = sample.sample_id, sample.variant
            if key in registered:
                raise ValueError(f"Duplicate sample {key}")
            if any(not sample.accepts(args) for args in sample.manual_cases):
                raise ValueError(f"Manual case outside domain of {key}")
            registered[key] = sample
    return registered
