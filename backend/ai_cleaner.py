"""Disabled AI-cleaning extension point for Uta Archive Phase 1.

The Phase 1 plan explicitly keeps AI cleaning disabled. This module therefore
passes records through unchanged and performs no network/API access.
"""
from collections.abc import Iterable, Mapping
from typing import Any


def clean_batch(records: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """Return records unchanged while the AI layer is disabled.

    - Does not call an AI provider.
    - Does not modify, copy, classify, or discard individual records.
    - Preserves record order and object identity.
    - Accepts any iterable, including generators.

    AI cleaning must not be enabled implicitly. A future implementation should
    be introduced only after separately validated samples and explicit approval.
    """
    if isinstance(records, (str, bytes, Mapping)) or not isinstance(records, Iterable):
        raise TypeError("records must be an iterable of record mappings")

    batch = list(records)
    for index, record in enumerate(batch):
        if not isinstance(record, Mapping):
            raise TypeError(f"records[{index}] must be a mapping")
    return batch
