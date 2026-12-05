"""Shared optimistic policy revision check; called under writer ownership."""
import hashlib
import json


def revision(policy):
    return hashlib.sha256(json.dumps(policy,sort_keys=True,separators=(",",":")).encode("utf-8")).hexdigest()


def check(policy,expected_revision):
    if expected_revision is not None and expected_revision!=revision(policy):
        raise ValueError("Workflow policy changed; refresh before saving")
