"""Every route offered in the settings dropdown must actually be served.

Two distinct failure modes, and this test only covers the first one:

1. **Silent remap** (offline, always checked). A retired id — e.g.
   ``deepseek-reasoner``, folded onto ``deepseek-flash`` since 2026-07-24 — still
   resolves, so the call succeeds but under a *different* model. The advisor's
   fallback guard then sees route != configured and discards every review: the
   feature looks enabled while doing nothing.

2. **Id the provider does not serve.** An id that simply does not exist passes
   check 1 and then fails at call time. Catching it needs the provider's own
   catalogue: some profiles declare one (``fallback_models``), the rest are
   covered by ``LIVE_CATALOGUE`` below — a dated snapshot of each provider's
   ``/v1/models``. A provider with neither is reported ``UNVERIFIED`` rather than
   silently passing, so coverage gaps stay visible.

Snapshot drift is expected (providers add models): a miss means re-verify live
and update the snapshot, not necessarily that the id is wrong.
"""
import os
import sys

sys.path.insert(0, "/home/ubuntu/.hermes/hermes-agent")

from pathlib import Path

import yaml

from hermes_cli.model_normalize import normalize_model_for_provider
from providers import get_provider_profile

# Overridable so the negative control can run against a throwaway manifest.
MANIFEST = Path(os.environ.get("ADVISOR_MANIFEST",
                               "/home/ubuntu/.hermes/plugins/advisor/plugin.yaml"))
# llama.cpp: the "model" is a filesystem path, not a catalogue id.
LOCAL_PROVIDERS = {"534"}

# Dated snapshots of each provider's own ``/v1/models``, queried live on
# 2026-12-12. Used for providers whose profile declares no catalogue
# (minimax-cn), so the offline check still covers every offered route.
# A miss here means "re-verify live, then update this snapshot" — providers add
# models, so a stale snapshot is a prompt to look, not proof the id is wrong.
SNAPSHOT_DATE = "2026-12-12"
LIVE_CATALOGUE = {
    "minimax-cn": (
        "MiniMax-M2", "MiniMax-M2.1", "MiniMax-M2.1-highspeed", "MiniMax-M2.5",
        "MiniMax-M2.5-highspeed", "MiniMax-M2.7", "MiniMax-M2.7-highspeed",
        "MiniMax-M3", "MiniMax-M3.1-Flash", "MiniMax-M4",
    ),
}

choices = (yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))["config_schema"]
           ["reviewer_route"]["choices"])

verified, unverified, bad = [], [], []
for route in choices:
    route = str(route or "").strip()
    if not route:
        continue
    provider, _, model = route.partition("/")  # only the first slash splits
    if provider in LOCAL_PROVIDERS:
        print(f"SKIP        {route}  (local provider, model is a path)")
        continue
    profile = get_provider_profile(provider)
    if profile is None:
        bad.append((route, "unknown provider"))
        continue

    normalized = normalize_model_for_provider(model, provider)
    if normalized != model:
        bad.append((route, f"retired/remapped -> {normalized}"))
        continue

    catalogue = tuple(getattr(profile, "fallback_models", ()) or ())
    source = "provider catalogue"
    if not catalogue:
        catalogue = LIVE_CATALOGUE.get(provider, ())
        source = f"live snapshot {SNAPSHOT_DATE}"
    if not catalogue:
        unverified.append(route)
        print(f"UNVERIFIED  {route}  (no catalogue declared, no snapshot; "
              f"normalization passes, server-side existence unproven)")
    elif model in catalogue:
        verified.append(route)
        print(f"OK          {route}  (in {source})")
    else:
        bad.append((route, f"not in {source} {catalogue} — re-verify live, then "
                           f"update the snapshot if the provider added the model"))

print()
for route, why in bad:
    print(f"FAIL        {route}: {why}")
if unverified:
    print(f"NOTE        {len(unverified)} route(s) unverified offline: "
          + ", ".join(unverified))
if bad:
    print(f"\n{len(bad)} route(s) invalid")
    raise SystemExit(1)
print(f"{len(verified)} route(s) verified against provider catalogues; "
      f"{len(unverified)} unverified")
