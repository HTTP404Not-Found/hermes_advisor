"""Every route offered in the settings dropdown must survive model normalization.

A retired id (e.g. deepseek-reasoner, folded onto deepseek-flash since 2026-07-24)
is a silent trap: the call succeeds under a DIFFERENT model, the advisor's
fallback guard then sees route!=configured and discards every review, so the
feature looks enabled while doing nothing.
"""
import sys

sys.path.insert(0, "/home/ubuntu/.hermes/hermes-agent")

from pathlib import Path

import yaml

from hermes_cli.model_normalize import normalize_model_for_provider
from providers import get_provider_profile

MANIFEST = Path("/home/ubuntu/.hermes/plugins/advisor/plugin.yaml")
LOCAL_PROVIDERS = {"534"}  # llama.cpp: the "model" is a filesystem path, not a catalogue id

choices = (yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))["config_schema"]
           ["reviewer_route"]["choices"])

bad = []
checked = 0
for route in choices:
    route = str(route or "").strip()
    if not route:
        continue
    provider, _, model = route.partition("/")
    if provider in LOCAL_PROVIDERS:
        print(f"SKIP  {route}  (local provider, model is a path)")
        continue
    profile = get_provider_profile(provider)
    if profile is None:
        bad.append((route, "unknown provider"))
        continue
    normalized = normalize_model_for_provider(model, provider)
    checked += 1
    if normalized != model:
        bad.append((route, f"retired/remapped -> {normalized}"))
    else:
        print(f"OK    {route}")

print()
if bad:
    for route, why in bad:
        print(f"FAIL  {route}: {why}")
    print(f"\n{len(bad)}/{checked} route(s) invalid")
    raise SystemExit(1)
print(f"ALL {checked} ROUTES VALID")
