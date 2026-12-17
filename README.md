# hermes_advisor

A **proactive advisor** implemented as a Hermes plugin: the main model runs the task as
usual, while a separate **read-only, zero-tool** reviewer model periodically inspects
the whole conversation and only injects advice when it finds the task drifting off.
The idea mirrors the advisor mode of MiniMax Code, but it runs entirely through the
Hermes plugin mechanism — the core is not modified.

> The plugin UI strings in `plugin.yaml` are in Traditional Chinese; this README is the
> English reference. See [README.zh-TW.md](README.zh-TW.md) for the original Chinese
> version.

---

## Installation

Clone it into the Hermes plugin directory. No extra dependencies are required:

```bash
git clone https://github.com/HTTP404Not-Found/hermes_advisor.git \
  ~/.hermes/plugins/advisor
```

The upstream original is on a private Gitea instance and can be cloned over SSH with
the Tailscale address instead:

```bash
git clone ssh://git@100.74.211.61:30009/yhw0213/hermes_advisor.git \
  ~/.hermes/plugins/advisor
```

Then reload the plugin list with `hermes plugins list`. The settings page is generated
automatically from the `config_schema` in `plugin.yaml` (Desktop → Settings → Plugins).

---

## Components

| File | Purpose |
|---|---|
| `__init__.py` | All of the logic: step ledger, mid-flight patrol, pre-delivery final review, route resolution, fallback guards, the `/advisor` command |
| `plugin.yaml` | Manifest and settings-page fields (six hooks, seven settings) |
| `tests/check_routes.py` | Validity check for the route list (see below) |

Hooks used: `pre_api_request`, `post_api_request`, `transform_tool_result`,
`pre_verify`, `on_session_start`, `on_session_end`.

The per-round step ledger is written to
`~/.hermes/plugin-data/advisor/<session>.jsonl`. Only rounds in which the **assistant
emitted a tool call** count as a step; a change of `turn_id` resets the counters.

---

## Configuration precedence

1. The `reviewer_route` setting on the plugin settings page (format `provider/model`)
2. When it is blank or malformed, the whole thing falls back to `auxiliary.advisor`
   (`provider` and `model` must both be present)

**Model ids containing slashes are encoded with a double slash**, for example a local
llama.cpp model:
`534//models/qwen4-abliterated/Qwen4-35B-A3B-abliterated-Mix-33G.gguf`.
Resolution splits on `partition("/")`, so only the first slash is a separator and every
slash after the provider is preserved verbatim.

`reviewer_route` **must be left empty when it should be empty**. If it contains a string
the resolver cannot turn into a route, the auxiliary model may fall back to the main
model — and the advisor would end up reviewing itself.

---

## Two fail-closed layers

- **Configuration layer** — if `auxiliary.advisor` does not provide both a provider and a
  model, review is disabled and one warning is logged.
- **Execution layer** — `call_llm` may fall back to the main model on a 429. The plugin
  treats the **actual route reported by `route_info`** as the truth: the **provider must
  be exactly equal**, and the model tolerates a provider's version suffix (for example
  `MiniMax-M4-20260101`). If it does not match, that review is discarded. Silence is
  better than letting the advisor review itself.

---

## Commands

`/advisor` (no argument = status), `/advisor on|off`, `/advisor every N` (1–200),
`/advisor route provider/model`, `/advisor route clear`.

The values are written into the same subtree the Desktop settings page uses, so a
change takes effect on the next tool round. The **commands themselves are registered
when the dashboard starts**, so adding or renaming one requires a dashboard restart.

---

## Tests

`tests/check_routes.py` verifies that every route offered in the settings dropdown is
actually served by its provider. It has to run inside a Hermes checkout, because it
imports `hermes_cli.model_normalize` and `providers`:

```bash
cd ~/.hermes/hermes-agent && env -u PYTHONPATH \
  ./venv/bin/python ~/.hermes/plugins/advisor/tests/check_routes.py
```

Two caveats that were observed while preparing this repository:

- The `./venv/bin/python` path above only exists on hosts where Hermes was installed as
  a virtualenv. A packaged Hermes installation ships a compiled `hermes` binary
  (`~/.hermes/hermes-agent/.hermes/bin/hermes`) and **no interpreter**, so the script
  cannot be run there as written.
- The script hardcodes the Linux host layout: `/home/ubuntu/.hermes/hermes-agent` is
  inserted into `sys.path`, and the default manifest path is
  `/home/ubuntu/.hermes/plugins/advisor/plugin.yaml`. On any other machine you have to
  override `ADVISOR_MANIFEST` and make the Hermes checkout importable.

Use Hermes' own Python: the system `python3` has neither `ruamel` (a `hermes_yaml`
dependency) nor `yaml` here, and `PYTHONPATH` shadows the venv's packages, so both have
to be avoided.

The check walks every route in the `plugin.yaml` dropdown and covers two distinct
failure modes:

1. **Silent remap** — a retired id (for example `deepseek-reasoner`, folded onto
   `deepseek-flash` on 2026-07-24) still resolves, so the call succeeds but under a
   *different* model. The fallback guard then sees *actual ≠ configured* and discards
   every review: the feature looks enabled while doing nothing.
2. **An id the provider does not serve at all** — such an id passes check 1 and only
   fails at call time. Catching it requires the provider's own catalogue: providers that
   declare `fallback_models` are queried directly, and the ones that do not (such as
   `minimax-cn`) are covered by the **dated snapshot** in `LIVE_CATALOGUE` inside
   `tests/check_routes.py`. A provider with neither is printed as `UNVERIFIED` instead
   of silently passing, so coverage gaps stay visible.

Snapshots do go stale (providers release new models). When a check fails, the meaning
is *re-verify live and then update the snapshot* — not necessarily that the id is
wrong. When you add a route, query that provider's `/v1/models` once to confirm it.

Negative control (proving the guard can actually go red, not just green forever):

```bash
ADVISOR_MANIFEST=/tmp/bad_manifest.yaml \
  ./venv/bin/python tests/check_routes.py   # expected rc=1
```

### Route validation status

Recorded on **2026-12-12** with live queries:

| Route | Catalogue source | Conclusion |
|---|---|---|
| `minimax-cn/MiniMax-M4` | `GET /v1/models` (10 ids) | id exists |
| `minimax-cn/MiniMax-M3.1-Flash` | same | id exists |
| `deepseek/deepseek-v4-pro` | `GET /v1/models` + a real chat completion | id exists and is accepted |
| `deepseek/deepseek-flash` | same | id exists and is accepted |

The two DeepSeek entries returned HTTP 200 and the `model` in the response was exactly
the requested id — no silent model swap. **But the reply content was empty**: with
`max_tokens=8` a thinking model spends the budget on reasoning, so those two prove only
that *the id is accepted by the server*, **not that the model is usable or that the
output quality is good**.

The offline snapshot in `tests/check_routes.py` is dated `2026-12-12` and lists ten
`minimax-cn` ids: `MiniMax-M2`, `MiniMax-M2.1`, `MiniMax-M2.1-highspeed`,
`MiniMax-M2.5`, `MiniMax-M2.5-highspeed`, `MiniMax-M2.7`, `MiniMax-M2.7-highspeed`,
`MiniMax-M3`, `MiniMax-M3.1-Flash`, `MiniMax-M4`.

---

## Git remote notes

SSH port `30009` is not exposed publicly, so SSH has to go through the Tailscale
address of the host that runs Gitea:

```
ssh://git@100.74.211.61:30009/yhw0213/hermes_advisor.git
```

The public domain `code.hwyuan.uk` resolves to `140.245.120.154`, but that path does
not carry SSH on port 30009. The older `code.http404.icu` name no longer has a DNS
record at all.

The key is `~/.ssh/github_zero` (named `openclaw-zero` on Gitea). The Gitea repository
is private, so anonymous web and API requests return 404 — that is expected behaviour.

This GitHub repository is the **public copy**.
