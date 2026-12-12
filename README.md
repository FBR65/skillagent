# skillagent

A small agent loop over any OpenAI-compatible `/chat/completions` endpoint. It has no
provider SDK: tools, skills, memory, MCP and A2A are implemented in this repository.

- **Model access**: one HTTP call per turn, no vendor client.
- **Tools**: derived from Python type hints; write actions require explicit approval.
- **Skills**: reads `SKILL.md` corpora in the format of `sf-scalar/skiLL.Md`.
- **Memory**: a Markdown wiki with frontmatter and `[[links]]`, plus a session log.
- **MCP**: acts as an MCP client (revision `2026-07-28`) and as an MCP server.
- **A2A**: acts as an A2A 1.0 agent (JSON-RPC, task store, streaming) and as a client.
- **HTTP API** (optional): JSON (`/chat`) plus an OpenAI-compatible facade
  (`/v1/chat/completions`, `/v1/models`) with JWT auth.

Status: all planned stages are built. Statement coverage is 100 %, the mutation suite has
36 mutants and no survivor. Evidence per stage is in `evidence/`.

## Requirements

| Item | Version |
|---|---|
| Python | 3.12 |
| `uv` | any current version |
| Endpoint | anything speaking `/v1/chat/completions` with tool calling |

## Install

```bash
git clone https://github.com/FBR65/skillagent.git
cd skillagent
uv sync
```

## Run

```bash
# one question, default profile (local llama-swap on 127.0.0.1:8080)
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

## Configuration

Precedence: command line > environment > TOML file > profile > default.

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
| `memory_dir` | `SKILLAGENT_MEMORY_DIR` | `~/.local/share/skillagent` | sessions, wiki, tasks |
| `wiki_index_budget` | — | `6000` | characters of `index.md` in the system prompt |
| `a2a.name` | `SKILLAGENT_A2A_NAME` | `skillagent` | name in the agent card |
| `a2a.description` | `SKILLAGENT_A2A_DESCRIPTION` | see `config.py` | description in the card |
| `a2a.host` | — | `127.0.0.1` | bind address |
| `a2a.port` | — | `8787` | port |
| `a2a.rpc_path` | — | `/rpc` | JSON-RPC path |
| `a2a.token` | `SKILLAGENT_A2A_TOKEN` | empty | required as soon as the host is not local |
| `a2a.max_body_bytes` | — | `1048576` | request body limit |
| `a2a.peers` | — | `[]` | allowed peer URLs for `a2a_send`; empty allows loopback only |
| `mcp.servers.<name>` | — | `{}` | stdio (`command`, `args`, `env`) or `url` |
| `api.jwt_secret` | `SKILLAGENT_API_JWT_SECRET` | empty | HS256 key; required for `--http` |
| `api.jwt_subjects` | — | `[]` | allowed `sub` values; empty allows any valid token |
| `api.jwt_ttl_s` | `SKILLAGENT_API_JWT_TTL_S` | `3600` | default lifetime of `skillagent token` |
| `api.max_concurrent_runs` | — | `4` | concurrent agent runs at the HTTP API |
| `api.max_queued_requests` | — | `16` | waiting requests (JSON and stream) above `api.max_concurrent_runs`; beyond that 429 |
| `api.max_body_bytes` | — | `1048576` | request body limit for `/chat` and the facade |
| `api.run_deadline_s` | — | `300` | wall-clock budget per request, counted from arrival, waiting included |
| `api.stream_ping_s` | — | `15` | seconds of silence before a `: ping` keeps the stream open |
| `api.allowed_hosts` | `SKILLAGENT_API_ALLOWED_HOSTS` | bind pair | accepted `Host` values; `*` stands for the port |
| `api.hide_details` | `SKILLAGENT_API_HIDE_DETAILS` | off | `/health` without model name and tool count |

Profiles:

| Profile | Endpoint | Model | Key source |
|---|---|---|---|
| `local` | `http://127.0.0.1:8080/v1` | `Nemotron-3.5-Bolt-E4B` | none needed |
| `cloud` | `https://ollama.com/v1` | `deepseek-v4.1-flash:1017` | `OLLAMA_API_KEY` |

TOML example:

```toml
profile = "cloud"
max_turns = 8

[a2a]
name = "recherche-agent"
description = "Answers questions from the note folder."
port = 8787
peers = ["http://127.0.0.1:8788"]

[mcp.servers.uhr]
command = "uvx"
args = ["mcp-server-time"]
```

## Tools

| Tool | Write | Purpose |
|---|---|---|
| `list_notes`, `read_note`, `search_notes` | no | read files under `notes_dir` |
| `write_note` | **yes** | write a file under `notes_dir` |
| `memory_search`, `memory_read`, `memory_lint` | no | wiki memory |
| `memory_write` | **yes** | write a wiki page |
| `skill_list`, `skill_load` | no | skill corpus |
| `a2a_send` | no | ask one allowed peer and return its answer |
| MCP tools | depends on server | registered under the server's names |

`write_note` and `memory_write` are the only write tools; any other tool marked as writing is
refused at registration. Both ask for approval on the terminal
(`Werkzeug write_note schreibt ({...}). Ausführen? [j/N]`); anything but `j`/`ja` means no
effect. In server mode (`serve`) there is no way to approve, so the task ends in the state
`wartet_freigabe` and nothing is written.

Tool arguments and every tool result are untrusted: file names are reduced to
`Path(x).name`, there is no `eval` and no shell.

## Skills

A skill is a directory with `SKILL.md`. Two readers exist, and the reader follows the content
(R112):

| Body | Reader | `format` |
|---|---|---|
| all 13 skiLL.Md sections | strict | `skiLL.Md` |
| anything else, with `name` and `description` | tolerant (Agent Skills) | `agent-skills` |
| neither | skipped with a reason | — |

The tolerant reader checks `name` (1–64, `a-z0-9-`, no leading/trailing or double hyphen) and
`description` (1–1024) and keeps `license`, `compatibility`, `metadata` and `allowed-tools`
unread. Skills without `triggers`/`tags` are found through words from their description.
`skill_list` shows the format and whether the folder carries `scripts/`.

**Skills are instructions, not programs.** `scripts/`, `references/` and `assets/` are never read
or started; `skill_load` says so when a folder carries `scripts/`. A skill whose steps use the
eleven tools works; one that needs a shell or a program does not (R115, R117, N3).

`skills sync <git-url>` clones a corpus into `skills_dir`. Files that do not parse are skipped
with a warning and never abort the run.

```bash
uv run python -m skillagent skills sync https://github.com/sf-scalar/skiLL.Md
uv run python -m skillagent skills list
```

## MCP: every server (ST10)

The client speaks three transports and four auth modes, chosen per server in the TOML:

| Setting | Values |
|---|---|
| `transport` | `stdio` (default with `command`), `http` (default with `url`), `sse` (older stream) |
| `auth` | `none`, `headers` (values may use `${VAR}`), `bearer` (token from `token_env`), `oauth-static` (token_url, client_id, client_secret), `oauth` (browser flow — **not built**, fails with a named reason) |
| capabilities | `tools`, `resources`, `prompts`; a capability the server does not offer is not called |
| versions | the revision the server offers is accepted and recorded; only unknown revisions fail |
| sessions | `Mcp-Session-Id` is kept, a `404` rebuilds it once |

`python3 scripts/mcp_matrix.py` runs four real servers (two stdio, two HTTP) and writes one row
per server with transport, version, capabilities and the result of a real tool call. Nothing is
ticked without a call. Result: `evidence/ST10.md`.

## Running skills inside a container (ST9)

A skill that brings `scripts/` can be run through one tool, `run_skill_script`, and only when
`[run] enabled = true` with an image. The run happens in rootless Podman:

| Limit | Value |
|---|---|
| network | `--network none` |
| skill folder | mounted `:ro` at `/skill` |
| container root | `--read-only`, `--cap-drop ALL`, `--security-opt no-new-privileges`, `--pids-limit 128`, `--memory 512m`, `--cpus 1` |
| writable | `/out` (tmpfs-sized by `run.out_max_bytes`) and a 32 MiB `/tmp` |
| environment | nothing passed in |
| time | `run.timeout_s` per run, `run.budget_s` per session, `run.max_parallel` at once |
| output | copied to `<run.out_dir>/<session>/<run-id>/`, paths reduced, depth and size checked, SHA-256 listed; the copy needs approval |

Exit codes are results, a missing image or missing podman is an error with a German text, and
nothing is pulled automatically (`skillagent pull-image`). `skillagent doctor` checks config,
corpus, notes, podman and the image without network. Three ready configurations live in
`examples/configs/` (notizen, skill-runner, doku-assistent) — see `docs/BLUEPRINT.md`.

**Live, not claimed:** a script inside the container reports `NETZ: blockiert`, `SKILL:
schreibgeschuetzt`, `WURZEL: schreibgeschuetzt`, `/out: schreibbar`, `uid=1000`.

## MCP

Server:

```bash
uv run python -m skillagent serve --mcp --mcp-port 8788
```

Tools over MCP: `skill_list`, `skill_load`, `memory_search`, `memory_read`, `memory_write`.
`memory_write` stays in `wartet_freigabe` over MCP, because the protocol has no approval step
this agent implements.

Client: configure `[mcp.servers.<name>]` and the tools appear in the loop as
`<server>_<tool>`. The client speaks revision `2026-07-28` and sends `MCP-Protocol-Version`,
`Mcp-Method` and `Mcp-Name`; a header that contradicts the body is rejected with `-32020`.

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

## HTTP API (optional)

Needs the `http` extra: `uv sync --extra http` (FastAPI and PyJWT). Without it, every other
command works unchanged and `--http` exits with code 1 and a hint.

```bash
export SKILLAGENT_API_JWT_SECRET="a-key-of-at-least-32-characters"
TOKEN=$(uv run python -m skillagent token --subject alice --ttl 600)
uv run python -m skillagent serve --http          # /chat, /health, /v1/..., /docs
```

| Endpoint | Auth | Purpose |
|---|---|---|
| `GET /health` | none | `{"status":"ok","modell":…,"werkzeuge":n}` |
| `POST /chat` | JWT | `{"frage":…,"sitzung":…}` → `{"antwort","schritte","stop_reason","sitzung","werkzeuge":[…]}` |
| `POST /v1/chat/completions` | JWT | OpenAI shape; `choices[0].message.content`, `finish_reason`, `usage` with zeros |
| `GET /v1/models` | JWT | one static entry `skillagent` |
| `/docs`, `/openapi.json` | JWT | generated documentation |

The A2A endpoints (`/.well-known/agent-card.json`, `/rpc`) keep their own auth (`a2a.token`)
and stay reachable on the same port, so an agent card remains discoverable without the JWT.

```bash
curl -s -X POST http://127.0.0.1:8787/chat \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"frage":"Wann startet der Kurs?","sitzung":"bash-1"}'
```

Rules the API enforces:

- **No caller tools.** `tools`, `tool_choice` and `functions` are refused with 422; the facade
  returns finished answers, not tool calls.
- **Streaming on both paths.** `POST /chat` with `"stream": true` answers `text/event-stream`
  with the catalog `start`, `token`, `werkzeug` (start/end), `ende`, `[DONE]`; the facade answers
  `chat.completion.chunk` frames and ends with `finish_reason` and `[DONE]`. While the model is
  silent the stream sends `: ping` every `api.stream_ping_s` seconds, so no proxy turns it into a
  504 (R97, R102). An error after the first byte arrives as a `fehler` event and then `[DONE]`;
  before the first byte the status code is the error (R99).
- **A client that disconnects ends the run at the next turn boundary** (R100): no further model
  call, the running turn and its tools finish, the session stays readable.
- **One queue for both paths (R110).** `api.max_concurrent_runs` run at once;
  `api.max_queued_requests` wait; beyond that both paths answer 429 with `Retry-After`.
  `api.run_deadline_s` counts from the request arriving, waiting time included.
- **Sessions are file names.** A name with `/`, `\` or `..` is refused (422); the stored name is
  `http-<slug(sub)>-<sha256(sub)[:6]>-<name>`, at most 64 characters, so two token holders never
  share a transcript, even when their subjects map to the same character set (R108).
- **Host check.** A `Host` header that does not match `api.allowed_hosts` (default: the bind
  pair) answers 421 (DNS rebinding). `127.0.0.1:*` follows the active port.
- **`/health` off loopback.** When `a2a.host` is not local (or `api.hide_details` is set), it
  answers only `{"status": "ok"}` — no model name, no tool count (R77).
- **Writes stay pending.** A tool that writes ends the answer with `stop_reason: wartet_freigabe`
  and writes nothing, exactly like A2A and MCP.
- **`--http` and `--mcp` are exclusive.** The MCP server replaces the A2A server; the HTTP API
  builds on it. Use two processes with two ports if you need both.

## Security model

| Rule | Effect |
|---|---|
| No secrets in logs | the API key never appears in `tools.log`, the transcript or an error message |
| Untrusted input | tool arguments, MCP results and A2A messages are data, not instructions |
| Write whitelist | only `write_note` and `memory_write` write, and only after approval |
| Network allowlist | `a2a_send` reaches `a2a.peers` only; loopback otherwise |
| Bind address | servers bind to `127.0.0.1`; a non-local bind requires a token, checked at start |
| Body limit | A2A rejects bodies above `a2a.max_body_bytes` with HTTP 413 |

## Known limits

| Limit | Detail |
|---|---|
| No approval in server mode | Writes over MCP or A2A always end in `wartet_freigabe`; no approval channel is implemented |
| No authentication on the MCP server | It binds to loopback only; non-local operation needs a token concept that is not built |
| Unbounded state | Sessions, tasks and wiki pages are never pruned; `tools.log` rotates at 10 MB, the wiki index has a budget |
| One thread per task | A2A runs each task in a thread; subscription streams poll the task store every 50 ms |
| Stream deadline | A stream ends after 30 s with a note; the task keeps running |
| No push notifications | A2A push webhooks are not implemented |
| Foreign implementations untested | A2A was verified agent-to-agent with two instances of this code, not against another implementation |
| Model stream ends, run does not | A client that stops reading ends the run at the next turn boundary; the turn already running (and its tools) finishes |
| Stream deadline in A2A only | The A2A stream ends after 30 s with a note; the HTTP streams stay open as long as the run does |

## Development

```bash
uv run pytest -q                                       # 342 passed, 1 skipped
uv run pytest -q --cov=skillagent                      # 100 %
uv run mypy --strict src                               # clean
uv run ruff check . && uv run ruff format --check .    # clean
bash scripts/mutants.sh                                # 54 of 54 killed
uv run python scripts/live_run.py local                # real run, local profile
uv run python scripts/live_run.py cloud                # real run, cloud profile
uv run python scripts/stream_live.py local             # streaming, both paths
uv run python scripts/two_agents_live.py               # two agents over A2A
```

Layout:

| Path | Content |
|---|---|
| `src/skillagent/config.py` | profiles, precedence, validation |
| `src/skillagent/llm.py` | one `/chat/completions` call |
| `src/skillagent/tools.py` | schema from type hints, registry, approval |
| `src/skillagent/builtin.py` | note and memory tools |
| `src/skillagent/wiki.py`, `memory.py` | wiki memory, sessions, tool log |
| `src/skillagent/skills.py` | SKILL.md parser and library |
| `src/skillagent/loop.py` | agent loop, system prompt |
| `src/skillagent/mcp_client.py`, `mcp_server.py` | MCP client and server |
| `src/skillagent/a2a_server.py`, `a2a_client.py`, `a2a_tasks.py` | A2A server, client, task store |
| `SPEC.md`, `evidence/` | contract and evidence per stage |

## License

MIT, see `LICENSE`.
