# skillagent

A small agent loop over any OpenAI-compatible `/chat/completions` endpoint, plus a farm of such
agents that a single orchestrator drives over A2A. No provider SDK: the loop, the tools, the
skills, the memory, the MCP and A2A handling are in this repository.

- **Model access** — one HTTP call per turn, no vendor client.
- **Tools** — schemas derived from Python type hints; write actions require explicit approval.
- **Skills** — a corpus of `SKILL.md` folders, read in two formats.
- **Memory** — a Markdown wiki with frontmatter and `[[links]]`, plus a session log.
- **MCP** — client and server, several transports and auth modes.
- **A2A** — agent card, JSON-RPC, task store, streaming; plus a client with a peer allowlist.
- **HTTP API** (optional) — JSON `/chat` and an OpenAI-compatible facade, JWT-protected.
- **Farm** — several agents with one skill each, a directory file, a dispatcher with deadlines
  and a fail-soft rule, per-run storage, and one HTTP entry point that only reaches the
  orchestrator.
- **Visibility** — live status on the terminal (`--watch`) and a read-only JSON overview.

MIT licensed.

## Contents

1. [Requirements](#requirements)
2. [Install](#install)
3. [Quick start](#quick-start)
4. [The farm](#the-farm)
5. [Configuration](#configuration)
6. [Tools](#tools)
7. [Skills](#skills)
8. [Running skill programs in a container](#running-skill-programs-in-a-container)
9. [MCP](#mcp)
10. [A2A](#a2a)
11. [HTTP API](#http-api)
12. [Operations](#operations)
13. [Security model](#security-model)
14. [Known limits](#known-limits)
15. [Development](#development)

## Requirements

| Item | Version |
|---|---|
| Python | 3.12 |
| `uv` | any current version |
| Endpoint | anything speaking `/v1/chat/completions` with tool calling |
| Podman (optional) | rootless, only for `run_skill_script` |
| FastAPI + PyJWT (optional) | only for the HTTP APIs (`uv sync --extra http`) |

## Install

```bash
git clone https://github.com/FBR65/skillagent.git
cd skillagent
uv sync
```

For the HTTP APIs (single agent and farm):

```bash
uv sync --extra http
```

## Quick start

```bash
# one question, profile `local` (llama-swap on 127.0.0.1:8080)
uv run python -m skillagent --once "Wann startet der Kurs?"

# interactive chat
uv run python -m skillagent

# other endpoint, other model
uv run python -m skillagent --profile cloud --once "Wann startet der Kurs?"

# tools and skills
uv run python -m skillagent tools
uv run python -m skillagent skills list
uv run python -m skillagent skills sync https://github.com/sf-scalar/skiLL.Md
```

A configuration file keeps the settings for one agent:

```toml
profile = "cloud"
model = "gpt-oss:120b"
max_turns = 8
skills_dir = "./skills"
notes_dir = "./notes"
memory_dir = "~/.local/share/skillagent"
```

```bash
uv run python -m skillagent --config agent.toml --once "Was steht in notiz.md?"
```

## The farm

A farm is a set of agents that each own exactly one skill, plus one agent that owns none of the
work but hands it out. The workers keep running as ordinary agents (`skillagent serve`); the
orchestrator runs as an ordinary agent too, with two extra tools.

```
                 POST /auftrag
                      │
              ┌───────▼────────┐
              │  orchestration │  farm_agents, farm_dispatch
              └───┬────────┬───┘
        A2A       │        │      A2A
          ┌───────▼──┐  ┌──▼────────┐
          │ worker 1 │  │ worker 2  │   each with one SKILL.md
          └──────────┘  └───────────┘
```

Three rules shape the design:

1. **The directory is the truth.** The orchestrator never remembers worker names; it reads them
   from `farm.toml` on every call.
2. **The caller reaches the orchestrator only.** There is no HTTP route to a worker. In farm mode
   the orchestrator does not even carry `a2a_send`.
3. **Code composes the answer.** The model writes one section; the request, the parts and the gaps
   come from the run's files.

### The directory file

```toml
[farm]
max_workers  = 8            # maximum number of [[agent]] entries
max_depth    = 3            # recursion limit, carried in the task marker
max_parts    = 8            # parts per dispatch
part_timeout_s   = 120      # deadline per part
total_budget_s   = 240      # deadline for the whole dispatch
keep_runs    = 50           # run folders kept under state_dir
still_seit_s = 300          # silence after which a run without a result is shown as hanging
run_keep_s   = 604800       # retention of the duplicate guard (7 days)
state_dir    = "./farm-state"

[[agent]]
name        = "uebersetzer"
url         = "http://127.0.0.1:8811"
token       = "shared-secret-for-this-worker"
skills      = ["uebersetzen-franzoesisch"]
description = "Translates French to German"

[[agent]]
name        = "raetsel"
url         = "http://127.0.0.1:8812"
token       = "another-secret"
skills      = ["zahlenraetsel-loesen"]
```

Checks performed on load, each with a message naming the file, the entry and the field:

| Check | Effect |
|---|---|
| required fields | `name`, `url`, `token`, non-empty `skills` |
| unique name and URL | duplicates are refused, both entry numbers named |
| scheme | `http` and `https` only |
| remote host | a URL that is not `127.0.0.1` or `localhost` needs `allow_remote = true` **and** `https` |
| size | more entries than `max_workers` is refused |
| syntax | invalid TOML is refused with the parser message |

### Tools of the orchestrator

`skillagent --farm farm.toml …` registers two tools instead of `a2a_send`:

| Tool | Purpose |
|---|---|
| `farm_agents` | one line per worker: name, URL, skills, reachable. Never the token. |
| `farm_dispatch` | one line per part, `agent \| task`, all parts in one call |

`farm_dispatch` accepts three shapes for its single `teile` parameter:

```
uebersetzer | Übersetze ins Deutsche: Je suis un nombre à deux chiffres …
raetsel | Löse dieses Rätsel: Ich bin eine zweistellige Zahl …

uebersetzer: Übersetze das        (colon form, accepted when the name is in the directory)

[{"agent": "uebersetzer", "auftrag": "…"}]   (JSON list, for callers that prefer it)
```

A rejected call returns a message that names the expected shape and the known workers; the call
does not raise. With `--farm` the orchestrator also gets the orchestrator skill preloaded: its
`Output format` section sits in the system prompt, and the four section names are checked on the
answer, with exactly one re-ask.

### What happens to a part

| Status | Meaning |
|---|---|
| `ok` | answered and the required sections are present |
| `format_fehlt` | answered, required sections still missing after one re-ask |
| `nicht erreichbar` | the worker did not answer its agent card |
| `zeitueberschreitung` | hit `part_timeout_s` or the dispatch budget |
| `fehler` | any other failure, with the message as text |

A failing part never aborts the job: the other parts finish, the run ends as `fertig` and the
failure appears under the gaps. When the total budget runs out the run still ends `fertig`, with
the code `budget`, and the parts that were still running are marked `zeitueberschreitung`.

### The task marker and the duplicate guard

Every task carries a first line written by the dispatcher:

```
[farm:run=cf8478984755;depth=1;seq=2]
```

The worker strips the line, records the pair `(run_id, seq)` in `<memory_dir>/farm-runs.jsonl` on
arrival, and stores the answer when the run finishes. A second delivery of the same pair returns
the stored answer instead of running the model again; a re-asked part carries `;nf=1`, is never
blocked and is not recorded twice. Entries older than `farm.run_keep_s` are removed when the
worker starts. A malformed marker or a depth at the limit is refused as a JSON-RPC error.

### Running a farm

```bash
# one worker per terminal (or a service)
uv run skillagent serve --config worker-uebersetzer.toml
uv run skillagent serve --config worker-raetsel.toml

# the orchestrator with the worker tools, in a terminal
uv run skillagent --config orchestrator.toml --farm farm.toml \
  --once "Übersetze dieses Rätsel und löse es."

# or as a service with the HTTP entry point
export SKILLAGENT_API_JWT_SECRET="a-key-of-at-least-32-characters"
uv run skillagent farm serve --registry farm.toml --state ./farm-state --port 8899
```

`skillagent farm start|status|stop` supervises processes through PID files in
`<state_dir>/prozesse/`:

```bash
uv run skillagent farm start --registry farm.toml \
  --arbeiter uebersetzer=worker-uebersetzer.toml \
  --arbeiter raetsel=worker-raetsel.toml          # a second call starts nothing twice
uv run skillagent farm status --registry farm.toml --watch --interval 2
uv run skillagent farm stop --registry farm.toml
```

`start` starts the orchestrator (the HTTP service) and one process per worker that has a
configuration; a worker without `--arbeiter` is reported as `keine Konfiguration`, not silently
skipped. `stop` sends `SIGTERM`, waits, then `SIGKILL`; the run folders stay. `status` shows
processes and runs:

```
Rolle       Name          Zustand   PID
orchestrator orchestrator  steht     -
Laeufe in der Ablage: 4

Lauf         Alter   Zustand     Teile                       Dauer     Stille
haengtbeispiel1 12 min  haengt      ok 1                          1400 ms   12 min
d28c7411b5b4 17 min  fertig      ok 2                          6706 ms   16 min
```

A run without `ergebnis.md` whose newest file is older than `farm.still_seit_s` is shown as
`haengt` with its silence. This is an indicator only: nothing is stopped or changed.

### Storage per run

```
<state_dir>/<run_id>/
  auftrag.json     request, depth, start time
  teile.jsonl      one line per part, written when the part finishes
  ergebnis.md      written only when the run ends normally
```

`auftrag.json` and `teile.jsonl` survive an aborted run; the missing `ergebnis.md` is the marker
for it. `keep_runs` folders are kept, older ones are deleted after every finished run. The
duplicate guard lives in each worker's `memory_dir`, not here, and is cleaned by its own
retention.

### The answer

The reply has four sections. Only one of them is model text:

| Section | Source |
|---|---|
| `Auftrag` | the request as it arrived |
| `Teile` | the run's `teile.jsonl` — worker, status, milliseconds |
| `Ergebnis` | the model |
| `Lücken` | failing parts, and every worker the model claims but the run does not contain |

A model that reports `raetsel: ok` for a worker that never ran therefore produces a gap, not a
success. If no dispatch happened at all, the answer says `keine Teile gelaufen` and names the
reason.

### Worker to worker

Workers may call each other directly. A worker's `[a2a] peers` list is its allowlist, and
`a2a_send` reaches only those URLs (loopback when the list is empty). This path is independent of
the orchestrator and stays available in normal mode; it is only the orchestrator in farm mode that
does not carry `a2a_send`.

## Configuration

Precedence: command line > environment > TOML file > profile > default.

### Agent

| Key | Environment | Default | Meaning |
|---|---|---|---|
| `profile` | `SKILLAGENT_PROFILE` | `local` | `local` or `cloud` |
| `base_url` | `OPENAI_BASE_URL` | from profile | OpenAI-compatible endpoint |
| `api_key` | `OPENAI_API_KEY` (wins over the profile variable) | from profile | bearer token |
| `model` | `SKILLAGENT_MODEL` | from profile | model id |
| `max_tokens` | `SKILLAGENT_MAX_TOKENS` | `4096` | cap per model answer |
| `max_turns` | `SKILLAGENT_MAX_TURNS` | `12` | cap of the loop |
| `temperature` | `SKILLAGENT_TEMPERATURE` | `0.2` | sampling value |
| `notes_dir` | `SKILLAGENT_NOTES_DIR` | `./notes` | root of the note tools |
| `skills_dir` | `SKILLAGENT_SKILLS_DIR` | `./skills` | SKILL.md corpus |
| `memory_dir` | `SKILLAGENT_MEMORY_DIR` | `~/.local/share/skillagent` | sessions, wiki, tasks, tool log |
| `wiki_index_budget` | — | `6000` | characters of `index.md` in the system prompt |

Profiles:

| Profile | Endpoint | Model | Key source |
|---|---|---|---|
| `local` | `http://127.0.0.1:8080/v1` | `Nemotron-3.5-Bolt-E4B` | none needed |
| `cloud` | `https://ollama.com/v1` | `deepseek-v4.1-flash:1017` | `OLLAMA_API_KEY` |

### A2A

| Key | Environment | Default | Meaning |
|---|---|---|---|
| `a2a.name` | `SKILLAGENT_A2A_NAME` | `skillagent` | name in the agent card |
| `a2a.description` | `SKILLAGENT_A2A_DESCRIPTION` | see `config.py` | description in the card |
| `a2a.host` | — | `127.0.0.1` | bind address |
| `a2a.port` | — | `8787` | port |
| `a2a.rpc_path` | — | `/rpc` | JSON-RPC path |
| `a2a.token` | `SKILLAGENT_A2A_TOKEN` | empty | required as soon as the host is not local |
| `a2a.max_body_bytes` | — | `1048576` | request body limit |
| `a2a.peers` | — | `[]` | allowed peer URLs for `a2a_send`; empty allows loopback only |

### HTTP APIs

| Key | Environment | Default | Meaning |
|---|---|---|---|
| `api.jwt_secret` | `SKILLAGENT_API_JWT_SECRET` | empty | HS256 key; required for `--http` and `farm serve` |
| `api.jwt_subjects` | — | `[]` | allowed `sub` values; empty allows any valid token |
| `api.jwt_ttl_s` | `SKILLAGENT_API_JWT_TTL_S` | `3600` | default lifetime of `skillagent token` |
| `api.max_concurrent_runs` | — | `4` | concurrent agent runs |
| `api.max_queued_requests` | — | `16` | waiting requests above that; beyond it 429 |
| `api.max_body_bytes` | — | `1048576` | body limit for `/chat` and the facade |
| `api.run_deadline_s` | — | `300` | wall-clock budget per request, waiting included |
| `api.stream_ping_s` | — | `15` | seconds of silence before a `: ping` |
| `api.allowed_hosts` | `SKILLAGENT_API_ALLOWED_HOSTS` | bind pair | accepted `Host` values; `*` stands for the port |
| `api.hide_details` | `SKILLAGENT_API_HIDE_DETAILS` | off | `/health` without model name and tool count |

### Sandbox

| Key | Default | Meaning |
|---|---|---|
| `run.enabled` | `false` | allow `run_skill_script` |
| `run.image` | empty | container image, never pulled automatically |
| `run.programs` | `python3,node,bash,sh` | allowed interpreters |
| `run.timeout_s` | `120` | per program |
| `run.budget_s` | `1800` | per session |
| `run.max_parallel` | `2` | containers at once |
| `run.out_dir` | `./out` | where `/out` is copied to |
| `run.out_max_bytes`, `run.out_max_files`, `run.out_depth` | `1048576`, `200`, `4` | limits of the copy |
| `run.partial_ok` | `false` | accept a run that hit its timeout |

## Tools

| Tool | Write | Purpose |
|---|---|---|
| `list_notes`, `read_note`, `search_notes` | no | read files under `notes_dir` |
| `write_note` | **yes** | write a file under `notes_dir` |
| `memory_search`, `memory_read`, `memory_lint` | no | wiki memory |
| `memory_write` | **yes** | write a wiki page |
| `skill_list`, `skill_load` | no | skill corpus |
| `run_skill_script` | no (writes only inside the container) | run a program that ships with a skill |
| `a2a_send` | no | ask one allowed peer and return its answer |
| `farm_agents`, `farm_dispatch` | no | only with `--farm`; replaces `a2a_send` |
| MCP tools | depends on server | registered as `<server>_<tool>` |

`write_note` and `memory_write` are the only write tools; any other tool marked as writing is
refused at registration. Both ask for approval on the terminal
(`Werkzeug write_note schreibt ({...}). Ausführen? [j/N]`); anything but `j`/`ja` means no
effect. In server mode (`serve`) there is no way to approve, so the task ends in the state
`wartet_freigabe` and nothing is written.

Tool arguments and every tool result are untrusted: file names are reduced to `Path(x).name`,
there is no `eval` and no shell.

## Skills

A skill is a directory with `SKILL.md`. Two readers exist, and the reader follows the content:

| Body | Reader | `format` |
|---|---|---|
| all 13 skiLL.Md sections | strict | `skiLL.Md` |
| anything else, with `name` and `description` | tolerant (Agent Skills) | `agent-skills` |
| neither | skipped with a reason | — |

The tolerant reader checks `name` (1–64, `a-z0-9-`, no leading/trailing or double hyphen) and
`description` (1–1024) and keeps `license`, `compatibility`, `metadata` and `allowed-tools`
unread. Skills without `triggers`/`tags` are found through words from their description.
`skill_list` shows the format and whether the folder carries `scripts/`.

`skill_load` returns a short form (under 800 characters) instead of the whole file: the
`Output format` section, a note about programs and the instruction not to quote it. A skill that
carries `scripts/` is announced as such, so the model does not try `run_skill_script` on a skill
that has none.

**Skills are instructions, not programs.** `scripts/`, `references/` and `assets/` are never read
by the loop; only `run_skill_script` starts a program, and only inside the container.

`skills sync <git-url>` clones a corpus into `skills_dir`. Files that do not parse are skipped with
a warning and never abort the run.

### Output sections are enforced

If a skill carries a section `## Output format` with section names in quotes, the answer is
checked against those names after the last turn. Missing sections trigger exactly one re-ask;
after that the answer is returned and the session records which sections were missing. A skill
preloaded with `--farm` is checked the same way, without a `skill_load` call.

## Running skill programs in a container

A skill that brings `scripts/` can be run through one tool, `run_skill_script`, and only when
`[run] enabled = true` with an image. The run happens in rootless Podman:

| Limit | Value |
|---|---|
| network | `--network none` |
| skill folder | mounted `:ro` at `/skill` |
| container root | `--read-only`, `--cap-drop ALL`, `--security-opt no-new-privileges`, `--pids-limit 128`, `--memory 512m`, `--cpus 1` |
| writable | `/out` (bounded by `run.out_max_bytes`) and a 32 MiB `/tmp` |
| environment | nothing passed in |
| time | `run.timeout_s` per run, `run.budget_s` per session, `run.max_parallel` at once |
| output | copied to `<run.out_dir>/<session>/<run-id>/`, paths reduced, depth and size checked, SHA-256 listed; the copy needs approval |

Exit codes are results, a missing image or missing podman is an error with a German text, and
nothing is pulled automatically (`skillagent pull-image`). `skillagent doctor` checks config,
corpus, notes, podman and the image without network. Three ready configurations live in
`examples/configs/` (notizen, skill-runner, doku-assistent); `docs/BLUEPRINT.md` describes how to
reuse them.

## MCP

Client: configure `[mcp.servers.<name>]` and the tools appear in the loop as `<server>_<tool>`.

| Setting | Values |
|---|---|
| `transport` | `stdio` (default with `command`), `http` (default with `url`), `sse` |
| `auth` | `none`, `headers` (values may use `${VAR}`), `bearer` (token from `token_env`), `oauth-static`, `oauth` (browser flow — not built, fails with a named reason) |
| capabilities | `tools`, `resources`, `prompts`; a capability the server does not offer is not called |
| versions | the revision the server offers is accepted and recorded; only unknown revisions fail |
| sessions | `Mcp-Session-Id` is kept, a `404` rebuilds it once |

Server:

```bash
uv run python -m skillagent serve --mcp --mcp-port 8788
```

Tools over MCP: `skill_list`, `skill_load`, `memory_search`, `memory_read`, `memory_write`.
`memory_write` stays in `wartet_freigabe` over MCP, because the protocol has no approval step this
agent implements. The client sends `MCP-Protocol-Version`, `Mcp-Method` and `Mcp-Name`; a header
that contradicts the body is rejected with `-32020`.

`python3 scripts/mcp_matrix.py` runs four real servers (two stdio, two HTTP) and writes one row per
server with transport, version, capabilities and the result of a real tool call.

## A2A

```bash
uv run python -m skillagent serve            # agent card at /.well-known/agent-card.json
```

Methods: `SendMessage`, `SendStreamingMessage` (SSE), `GetTask`, `ListTasks`, `CancelTask`,
`SubscribeToTask`, `GetExtendedAgentCard`. Protocol version `1.0`; unsupported versions get
`-32009`, unknown tasks `-32001`, non-cancelable tasks `-32002`, unsupported operations
`-32004`.

Peers are reached through `a2a_send`, and only URLs listed in `a2a.peers` are allowed; with an
empty list only loopback hosts work. Server mode cannot approve writes, so a peer asking for a
write gets a task in `wartet_freigabe`.

A task text may start with the farm marker described above; the worker then strips it, checks the
duplicate guard and rejects a malformed marker or an exhausted depth. Two workers can therefore be
driven by the farm dispatcher and by each other at the same time.

## HTTP API

Two separate services exist: the agent API (`serve --http`, one agent) and the farm API
(`farm serve`, one orchestrator). Both need `uv sync --extra http`; without the extra, every other
command works unchanged and the service exits with code 1 and a hint. Both bind to `127.0.0.1`
unless configured otherwise, and both require `api.jwt_secret`.

```bash
export SKILLAGENT_API_JWT_SECRET="a-key-of-at-least-32-characters"
TOKEN=$(uv run python -m skillagent token --subject alice --ttl 600)
uv run python -m skillagent serve --http          # /chat, /health, /v1/..., /docs
```

### Agent API

| Endpoint | Auth | Purpose |
|---|---|---|
| `GET /health` | none | `{"status":"ok","modell":…,"werkzeuge":n}` |
| `POST /chat` | JWT | `{"frage":…,"sitzung":…}` → `{"antwort","schritte","stop_reason","sitzung","werkzeuge":[…]}` |
| `POST /v1/chat/completions` | JWT | OpenAI shape; `choices[0].message.content`, `finish_reason`, `usage` with zeros |
| `GET /v1/models` | JWT | one static entry `skillagent` |
| `/docs`, `/openapi.json` | JWT | generated documentation |

```bash
curl -s -X POST http://127.0.0.1:8787/chat \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"frage":"Wann startet der Kurs?","sitzung":"bash-1"}'
```

Rules the agent API enforces:

- **No caller tools.** `tools`, `tool_choice` and `functions` are refused with 422; the facade
  returns finished answers, not tool calls.
- **Streaming on both paths.** `POST /chat` with `"stream": true` answers `text/event-stream` with
  `start`, `token`, `werkzeug` (start/end), `ende`, `[DONE]`; the facade answers
  `chat.completion.chunk` frames and ends with `finish_reason` and `[DONE]`. While the model is
  silent the stream sends `: ping` every `api.stream_ping_s` seconds, so no proxy turns it into a
  504. An error after the first byte arrives as a `fehler` event and then `[DONE]`; before the
  first byte the status code is the error.
- **A client that disconnects ends the run at the next turn boundary.** No further model call, the
  running turn and its tools finish, the session stays readable.
- **One queue for both paths.** `api.max_concurrent_runs` run at once, `api.max_queued_requests`
  wait, beyond that both paths answer 429 with `Retry-After`. `api.run_deadline_s` counts from the
  request arriving, waiting time included.
- **Sessions are file names.** A name with `/`, `\` or `..` is refused (422); the stored name is
  `http-<slug(sub)>-<sha256(sub)[:6]>-<name>`, at most 64 characters, so two token holders never
  share a transcript.
- **Host check.** A `Host` header that does not match `api.allowed_hosts` answers 421 (DNS
  rebinding).
- **`/health` off loopback.** When `a2a.host` is not local (or `api.hide_details` is set), it
  answers only `{"status": "ok"}`.
- **Writes stay pending.** A tool that writes ends the answer with `stop_reason: wartet_freigabe`
  and writes nothing, exactly like A2A and MCP.
- **`--http` and `--mcp` are exclusive.** The MCP server replaces the A2A server; the HTTP API
  builds on it.

### Farm API

```bash
uv run skillagent farm serve --registry farm.toml --state ./farm-state --port 8899
```

| Endpoint | Auth | Purpose |
|---|---|---|
| `GET /health` | none | `{"status":"ok"}` |
| `GET /farm/agenten` | JWT | the directory: name, URL, skills. Neither the token nor a reachability probe |
| `GET /farm/laeufe` | JWT | read-only overview of the stored runs |
| `POST /auftrag` | JWT | `{"auftrag":…,"teile":…,"warte":…,"strom":…}` |
| `GET /auftrag/{run_id}` | JWT | `{"run_id","status","ergebnis","code"}` |

`POST /auftrag` takes the request text, optionally the parts (`"uebersetzer | …"` lines), and one
of two modes:

| Body | Answer |
|---|---|
| `{"auftrag": "…", "warte": true}` | waits and returns the finished result |
| `{"auftrag": "…", "warte": false}` | `{"run_id": …, "status": "angenommen"}` |
| `{"auftrag": "…", "strom": true}` | `text/event-stream` with `start`, `teile`, `ende`, `[DONE]` and `: ping` every 15 s |
| `strom` together with `warte` | 422 |

Error shape everywhere:

```json
{"error": {"message": "Der Auftrag ist leer", "type": "auftrag", "code": "leer"}}
```

| Status | `code` | Cause |
|---|---|---|
| 401 | `token` | missing, invalid or not in `api.jwt_subjects` |
| 404 | `unbekannt` | no such run |
| 404 | `aufgeraeumt` | the run folder exists but its result was removed |
| 413 | `zu_gross` | body above `max_body_bytes` (65536 by default in the farm API) |
| 421 | `host` | `Host` header not in `api.allowed_hosts` |
| 422 | `leer`, `beides`, `form` | empty request, `strom`+`warte`, malformed run id |

The farm API never touches a worker. `/farm/agenten` reads the directory file; `/farm/laeufe`
reads the run folders.

### Overview

`GET /farm/laeufe` returns one entry per run, newest first:

```json
{"laeufe": [{"run_id": "d28c7411b5b4", "auftrag": "Übersetze das Rätsel …", "depth": 0,
             "start": 1797166504.9,
             "teile": {"ok": 2, "format_fehlt": 0, "nicht erreichbar": 0,
                       "zeitueberschreitung": 0, "fehler": 0},
             "anzahl": 2, "dauer_ms": 6706, "fertig": true,
             "still_seit_s": 1008.4, "haengt": false}]}
```

`haengt` is true when a run has no result and no file younger than `farm.still_seit_s`. It is an
indicator, not an action.

## Operations

| Task | Command |
|---|---|
| start orchestrator and workers | `skillagent farm start --registry farm.toml --arbeiter name=path …` |
| show state, follow it | `skillagent farm status --registry farm.toml [--watch --interval 2]` |
| stop everything | `skillagent farm stop --registry farm.toml` |
| list the directory only | `skillagent farm agents --registry farm.toml` |
| issue a token | `skillagent farm token --subject name --registry farm.toml` |
| single agent, one question | `skillagent --config agent.toml --once "…"` |
| single agent as service | `skillagent serve --config agent.toml [--http]` |
| check configuration | `skillagent doctor --config agent.toml` |

Logs and state:

| Path | Content |
|---|---|
| `<memory_dir>/tools.log` | one line per tool call: session, tool, argument hash, ok, ms, and `run_id` when the call ran inside a farm part. Rotates at 10 MB |
| `<memory_dir>/sessions/<name>.jsonl` | the transcript of one session |
| `<memory_dir>/tasks.jsonl` | A2A tasks and their state |
| `<memory_dir>/farm-runs.jsonl` | the duplicate guard of that worker |
| `<state_dir>/<run_id>/` | one run: request, parts, result |
| `<state_dir>/prozesse/*.pid` | PIDs written by `farm start` |

A run is analysable across agents: the same `run_id` appears in the orchestrator's run folder, in
every part line and in each worker's tool log lines.

## Security model

| Rule | Effect |
|---|---|
| No secrets in logs | the API key never appears in `tools.log`, the transcript or an error message |
| Untrusted input | tool arguments, MCP results and A2A messages are data, not instructions |
| Write whitelist | only `write_note` and `memory_write` write, and only after approval |
| Network allowlist | `a2a_send` reaches `a2a.peers` only; the farm dispatcher reaches the directory only |
| Bind address | servers bind to `127.0.0.1`; a non-local bind requires a token, checked at start |
| Remote workers | a worker URL outside loopback needs `allow_remote = true` and `https` |
| No worker route | the farm API has no endpoint that reaches a worker; `a2a_send` is not registered in farm mode |
| Body limit | A2A and the farm API reject bodies above their limit |
| Tokens never leave | `farm_agents` and `/farm/agenten` print name, URL and skills, never the token |

## Known limits

| Limit | Detail |
|---|---|
| No approval in server mode | Writes over MCP or A2A always end in `wartet_freigabe`; no approval channel is implemented |
| No authentication on the MCP server | It binds to loopback only; non-local operation needs a token concept that is not built |
| Unbounded state | Sessions, tasks and wiki pages are never pruned; `tools.log` rotates at 10 MB, run folders are bounded by `keep_runs` |
| One thread per task | A2A runs each task in a thread; subscription streams poll the task store every 50 ms |
| Stream deadline in A2A | The A2A stream ends after 30 s with a note; the task keeps running |
| No push notifications | A2A push webhooks are not implemented |
| Foreign implementations untested | A2A was verified agent-to-agent with two instances of this code |
| No TLS in the farm API | It speaks plain HTTP on `127.0.0.1`; a reverse proxy terminates TLS |
| No restart supervision | `farm start` starts what is not running; a crashed process is restarted by the next `start`, not automatically |
| Silence is a file observation | A part that computes without writing is shown as hanging after `farm.still_seit_s`, although it works |
| One model per worker | A worker uses its configuration; different models per worker means different configuration files |
| Budget does not kill threads | A part that runs when the budget expires writes its result at its own deadline; the process continues briefly |
| Result text is model text | `Ergebnis` is the model's own summary and is not checked for truth; only `Auftrag`, `Teile` and `Lücken` come from files |
| Duplicate guard is per worker | Two workers that share a `memory_dir` share the guard file; separate directories mean separate guards |

## Development

```bash
uv run pytest -q                                       # 553 passed, 2 skipped, 5 deselected
uv run pytest -q --cov=skillagent                      # line coverage
uv run mypy --strict src                               # clean
uv run ruff check . && uv run ruff format --check .    # clean
bash scripts/mutants.sh                                # mutation suite
uv run python scripts/live_run.py local                # real run, local profile
uv run python scripts/live_run.py cloud                # real run, cloud profile
uv run python scripts/stream_live.py local             # streaming, both paths
uv run python scripts/two_agents_live.py               # two agents over A2A
uv run python scripts/farm_echtlauf.py                 # farm over the HTTP API
```

Layout:

| Path | Content |
|---|---|
| `src/skillagent/config.py` | profiles, precedence, validation |
| `src/skillagent/llm.py` | one `/chat/completions` call |
| `src/skillagent/tools.py` | schema from type hints, registry, approval |
| `src/skillagent/builtin.py` | note and memory tools |
| `src/skillagent/wiki.py`, `memory.py` | wiki memory, sessions, tool log |
| `src/skillagent/skills.py`, `format_check.py` | SKILL.md parser, library, output sections |
| `src/skillagent/loop.py` | agent loop, system prompt, re-ask |
| `src/skillagent/mcp_client.py`, `mcp_server.py`, `mcp_tools.py` | MCP |
| `src/skillagent/a2a_server.py`, `a2a_client.py`, `a2a_tasks.py` | A2A server, client, task store |
| `src/skillagent/api.py` | HTTP API of one agent, OpenAI facade |
| `src/skillagent/farm.py` | directory parsing, `farm_agents`, `farm_dispatch` |
| `src/skillagent/farm_dispatch.py` | parts, deadlines, marker, duplicate guard |
| `src/skillagent/farm_api.py` | farm HTTP API, JWT, streaming |
| `src/skillagent/farm_ablage.py` | run folders, retention, overview |
| `src/skillagent/farm_supervisor.py` | `start`, `stop`, `status`, PID files |
| `src/skillagent/farm_answer.py` | answer sections from files, false-claim check |
| `src/skillagent/farm_context.py` | run id in the tool log and in the answer step |
| `skills/`, `examples/configs/`, `docs/` | example skills, ready configurations, blueprint |
| `tests/`, `scripts/`, `evidence/` | test suite, live-run scripts, measurement records |

## License

MIT, see `LICENSE`.
