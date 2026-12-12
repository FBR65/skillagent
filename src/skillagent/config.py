"""Configuration: profiles, environment, TOML."""

from __future__ import annotations

import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Any


class ConfigError(Exception):
    """Invalid or missing configuration."""


@dataclass(frozen=True)
class Profile:
    """One named endpoint profile."""

    base_url: str
    model: str
    key_env: str | None


PROFILES: dict[str, Profile] = {
    "local": Profile("http://127.0.0.1:8080/v1", "Nemotron-3.5-Bolt-E4B", None),
    "cloud": Profile("https://ollama.com/v1", "deepseek-v4.1-flash:1017", "OLLAMA_API_KEY"),
}

A2A_KEYS: frozenset[str] = frozenset(
    {
        "name",
        "description",
        "host",
        "port",
        "rpc_path",
        "token",
        "max_body_bytes",
        "peers",
        "task_deadline_s",
    }
)

API_KEYS: frozenset[str] = frozenset(
    {
        "jwt_secret",
        "jwt_subjects",
        "jwt_ttl_s",
        "max_concurrent_runs",
        "max_queued_requests",
        "queue_wait_s",
        "max_body_bytes",
        "run_deadline_s",
        "stream_ping_s",
        "allowed_hosts",
        "hide_details",
    }
)


@dataclass(frozen=True)
class AgentConfig:
    """Resolved configuration for one agent run."""

    profile: str
    base_url: str
    api_key: str
    model: str
    max_tokens: int
    max_turns: int
    temperature: float
    notes_dir: Path
    skills_dir: Path
    memory_dir: Path
    wiki_index_budget: int
    a2a_name: str
    a2a_description: str
    a2a_host: str
    a2a_port: int
    a2a_rpc_path: str
    a2a_token: str
    a2a_max_body_bytes: int
    a2a_peers: tuple[str, ...]
    a2a_task_deadline_s: float = 300.0
    api_jwt_secret: str = ""
    api_jwt_subjects: tuple[str, ...] = ()
    api_jwt_ttl_s: int = 3600
    api_max_concurrent_runs: int = 4
    api_max_queued_requests: int = 16
    api_queue_wait_s: float = 60.0
    api_max_body_bytes: int = 1048576
    api_run_deadline_s: float = 300.0
    api_stream_ping_s: float = 15.0
    api_allowed_hosts: tuple[str, ...] = ()
    api_hide_details: bool = False
    run_enabled: bool = False
    run_image: str = ""
    run_programs: tuple[str, ...] = ("python3", "node", "bash", "sh")
    run_timeout_s: float = 120.0
    run_queue_deadline_s: float = 30.0
    run_budget_s: float = 1800.0
    run_max_output_bytes: int = 65536
    run_max_parallel: int = 2
    run_out_dir: Path = Path("./out")
    run_out_max_bytes: int = 268435456
    run_out_max_files: int = 200
    run_out_depth: int = 4
    run_partial_ok: bool = False
    mcp_servers: tuple[dict[str, Any], ...] = ()


RUN_KEYS: frozenset[str] = frozenset(
    {
        "enabled",
        "image",
        "programs",
        "timeout_s",
        "queue_deadline_s",
        "budget_s",
        "max_output_bytes",
        "max_parallel",
        "out_dir",
        "out_max_bytes",
        "out_max_files",
        "out_depth",
        "partial_ok",
    }
)

VALID_KEYS: frozenset[str] = frozenset(f.name for f in fields(AgentConfig)) | {
    "a2a",
    "api",
    "run",
    "mcp",
}

ENV_MAP: dict[str, str] = {
    "SKILLAGENT_PROFILE": "profile",
    "OPENAI_BASE_URL": "base_url",
    "OPENAI_API_KEY": "api_key",
    "SKILLAGENT_MODEL": "model",
    "SKILLAGENT_MAX_TOKENS": "max_tokens",
    "SKILLAGENT_MAX_TURNS": "max_turns",
    "SKILLAGENT_TEMPERATURE": "temperature",
    "SKILLAGENT_NOTES_DIR": "notes_dir",
    "SKILLAGENT_SKILLS_DIR": "skills_dir",
    "SKILLAGENT_MEMORY_DIR": "memory_dir",
    "SKILLAGENT_A2A_TOKEN": "a2a_token",
    "SKILLAGENT_A2A_NAME": "a2a_name",
    "SKILLAGENT_A2A_DESCRIPTION": "a2a_description",
    "SKILLAGENT_API_JWT_SECRET": "api_jwt_secret",
    "SKILLAGENT_API_JWT_TTL_S": "api_jwt_ttl_s",
    "SKILLAGENT_API_JWT_SUBJECTS": "api_jwt_subjects",
    "SKILLAGENT_API_ALLOWED_HOSTS": "api_allowed_hosts",
    "SKILLAGENT_API_HIDE_DETAILS": "api_hide_details",
    "SKILLAGENT_API_RUN_DEADLINE_S": "api_run_deadline_s",
    "SKILLAGENT_API_STREAM_PING_S": "api_stream_ping_s",
}

_INT_KEYS = frozenset(
    {
        "max_tokens",
        "max_turns",
        "wiki_index_budget",
        "a2a_port",
        "a2a_max_body_bytes",
        "api_jwt_ttl_s",
        "api_max_concurrent_runs",
        "api_max_queued_requests",
        "api_queue_wait_s",
        "api_max_body_bytes",
        "run_max_output_bytes",
        "run_max_parallel",
        "run_out_max_bytes",
        "run_out_max_files",
        "run_out_depth",
    }
)
_FLOAT_KEYS = frozenset(
    {
        "temperature",
        "a2a_task_deadline_s",
        "api_run_deadline_s",
        "api_stream_ping_s",
        "api_queue_wait_s",
        "run_timeout_s",
        "run_queue_deadline_s",
        "run_budget_s",
    }
)
_PATH_KEYS = frozenset({"notes_dir", "skills_dir", "memory_dir", "run_out_dir"})
_BOOL_KEYS = frozenset({"api_hide_details", "run_enabled", "run_partial_ok"})
_TUPLE_KEYS = frozenset({"api_allowed_hosts", "run_programs"})

DEFAULT_MEMORY_DIR = Path("~/.local/share/skillagent")


def _coerce(key: str, value: Any) -> Any:
    """Turn a raw TOML/env value into the field's type."""
    if key in _INT_KEYS:
        try:
            return int(value)
        except (TypeError, ValueError) as exc:
            raise ConfigError(
                f"Schlüssel {key!r} braucht eine ganze Zahl, bekam {value!r}"
            ) from exc
    if key in _FLOAT_KEYS:
        try:
            return float(value)
        except (TypeError, ValueError) as exc:
            raise ConfigError(f"Schlüssel {key!r} braucht eine Zahl, bekam {value!r}") from exc
    if key in _PATH_KEYS:
        return Path(str(value)).expanduser()
    if key in _BOOL_KEYS:
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in {"1", "true", "ja", "yes", "an"}
    if key in _TUPLE_KEYS:
        if isinstance(value, str):
            return tuple(teil.strip() for teil in value.split(",") if teil.strip())
        return tuple(str(teil) for teil in value)
    if key in {"a2a_peers", "api_jwt_subjects"}:
        if isinstance(value, str):
            return tuple(part.strip() for part in value.split(",") if part.strip())
        return tuple(str(part) for part in value)
    return value


def _validate_mcp(entry: Any) -> dict[str, Any]:
    """Check one `[[mcp.servers]]` entry (R04)."""
    if not isinstance(entry, dict):
        raise ConfigError("Jeder Eintrag in [[mcp.servers]] muss eine Tabelle sein")
    name = str(entry.get("name") or "").strip()
    if not name:
        raise ConfigError("Ein Eintrag in [[mcp.servers]] braucht einen Namen")
    hat_command = bool(entry.get("command"))
    hat_url = bool(entry.get("url"))
    if hat_command and hat_url:
        raise ConfigError(f"MCP-Server {name!r} hat 'command' und 'url'. Erlaubt ist genau eines.")
    if not hat_command and not hat_url:
        raise ConfigError(
            f"MCP-Server {name!r} hat weder 'command' noch 'url'. Setze eines von beiden."
        )
    if hat_url and not str(entry["url"]).startswith(("http://", "https://")):
        raise ConfigError(f"MCP-Server {name!r}: 'url' muss mit http:// oder https:// beginnen")
    transport = str(entry.get("transport") or ("http" if hat_url else "stdio"))
    if transport not in {"stdio", "http", "sse"}:
        raise ConfigError(
            f"MCP-Server {name!r}: unbekannter Transport {transport!r}. Erlaubt: stdio, http, sse"
        )
    anmeldung = str(entry.get("auth") or "none")
    if anmeldung not in {"none", "headers", "bearer", "oauth", "oauth-static"}:
        raise ConfigError(
            f"MCP-Server {name!r}: unbekannte Anmeldeart {anmeldung!r}. "
            f"Erlaubt: none, headers, bearer, oauth, oauth-static"
        )
    return {
        "name": name,
        "url": str(entry.get("url")) if hat_url else None,
        "command": str(entry.get("command")) if hat_command else None,
        "args": [str(a) for a in entry.get("args", [])],
        "env": {str(k): str(v) for k, v in (entry.get("env") or {}).items()},
        "timeout": float(entry.get("timeout", 30.0)),
        "transport": transport,
        "auth": anmeldung,
        "headers": {str(k): str(v) for k, v in (entry.get("headers") or {}).items()},
        "token_env": str(entry.get("token_env") or ""),
        "oauth": dict(entry.get("oauth") or {}),
    }


def _read_toml(path: Path) -> dict[str, Any]:
    """Read the TOML file and flatten the `[a2a]` table."""
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    flat: dict[str, Any] = {}
    for key, value in raw.items():
        if key not in VALID_KEYS:
            erlaubt = ", ".join(sorted(VALID_KEYS))
            raise ConfigError(
                f"Unbekannter Schlüssel in der TOML-Datei: {key!r}. Erlaubt: {erlaubt}"
            )
        if key == "a2a":
            if not isinstance(value, dict):
                raise ConfigError("Der Abschnitt [a2a] muss eine Tabelle sein")
            for sub, sub_value in value.items():
                if sub not in A2A_KEYS:
                    erlaubt_a2a = ", ".join(sorted(A2A_KEYS))
                    raise ConfigError(
                        f"Unbekannter Schlüssel in [a2a]: {sub!r}. Erlaubt: {erlaubt_a2a}"
                    )
                flat[f"a2a_{sub}"] = sub_value
        elif key == "api":
            if not isinstance(value, dict):
                raise ConfigError("Der Abschnitt [api] muss eine Tabelle sein")
            for sub, sub_value in value.items():
                if sub not in API_KEYS:
                    erlaubt_api = ", ".join(sorted(API_KEYS))
                    raise ConfigError(
                        f"Unbekannter Schlüssel in [api]: {sub!r}. Erlaubt: {erlaubt_api}"
                    )
                flat[f"api_{sub}"] = sub_value
        elif key == "run":
            if not isinstance(value, dict):
                raise ConfigError("Der Abschnitt [run] muss eine Tabelle sein")
            for sub, sub_value in value.items():
                if sub not in RUN_KEYS:
                    erlaubt_run = ", ".join(sorted(RUN_KEYS))
                    raise ConfigError(
                        f"Unbekannter Schlüssel in [run]: {sub!r}. Erlaubt: {erlaubt_run}"
                    )
                flat[f"run_{sub}"] = sub_value
        elif key == "mcp":
            if not isinstance(value, dict) or "servers" not in value:
                raise ConfigError(
                    "Der Abschnitt [mcp] braucht eine Liste [[mcp.servers]] mit Einträgen"
                )
            eintraege = value["servers"]
            if not isinstance(eintraege, list):
                raise ConfigError("[[mcp.servers]] muss eine Liste sein")
            flat["mcp_servers"] = tuple(_validate_mcp(entry) for entry in eintraege)
        else:
            flat[key] = value
    return flat


def _from_env(env: Mapping[str, str]) -> dict[str, Any]:
    """Collect the known environment variables."""
    found: dict[str, Any] = {}
    for env_name, key in ENV_MAP.items():
        if env_name in env:
            found[key] = env[env_name]
    return found


def load_config(
    cli: Mapping[str, Any] | None = None,
    toml_path: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> AgentConfig:
    """Load the configuration (CLI > env > TOML > profile default)."""
    environment = dict(os.environ) if env is None else dict(env)
    layers: list[dict[str, Any]] = []

    layer_toml = _read_toml(toml_path) if toml_path is not None and toml_path.exists() else {}
    layer_env = _from_env(environment)
    layer_cli = dict(cli or {})

    unknown_cli = set(layer_cli) - VALID_KEYS
    if unknown_cli:
        erlaubt = ", ".join(sorted(VALID_KEYS))
        raise ConfigError(f"Unbekannte Angabe: {sorted(unknown_cli)}. Erlaubt: {erlaubt}")

    layers.extend([layer_toml, layer_env, layer_cli])
    merged: dict[str, Any] = {}
    for layer in layers:
        for key, value in layer.items():
            merged[key] = _coerce(key, value) if key != "profile" else value

    name = str(merged.pop("profile", "local"))
    if name not in PROFILES:
        erlaubt = ", ".join(sorted(PROFILES))
        raise ConfigError(f"Unbekanntes Profil {name!r}. Erlaubt: {erlaubt}")
    profile = PROFILES[name]

    values: dict[str, Any] = {
        "profile": name,
        "base_url": profile.base_url,
        "api_key": "",
        "model": profile.model,
        "max_tokens": 4096,
        "max_turns": 12,
        "temperature": 0.2,
        "notes_dir": Path("./notes"),
        "skills_dir": Path("./skills"),
        "memory_dir": DEFAULT_MEMORY_DIR,
        "wiki_index_budget": 6000,
        "a2a_name": "skillagent",
        "a2a_description": "Kleiner Agent über jeden OpenAI-kompatiblen Endpunkt.",
        "a2a_host": "127.0.0.1",
        "a2a_port": 8787,
        "a2a_rpc_path": "/rpc",
        "a2a_token": "",
        "a2a_task_deadline_s": 300.0,
        "a2a_max_body_bytes": 1048576,
        "a2a_peers": (),
        "api_jwt_secret": "",
        "api_jwt_subjects": (),
        "api_jwt_ttl_s": 3600,
        "api_max_concurrent_runs": 4,
        "api_max_queued_requests": 16,
        "api_queue_wait_s": 60.0,
        "api_max_body_bytes": 1048576,
        "api_run_deadline_s": 300.0,
        "api_stream_ping_s": 15.0,
        "api_allowed_hosts": (),
        "api_hide_details": False,
        "run_enabled": False,
        "run_image": "",
        "run_programs": ("python3", "node", "bash", "sh"),
        "run_timeout_s": 120.0,
        "run_queue_deadline_s": 30.0,
        "run_budget_s": 1800.0,
        "run_max_output_bytes": 65536,
        "run_max_parallel": 2,
        "run_out_dir": Path("./out"),
        "run_out_max_bytes": 268435456,
        "run_out_max_files": 200,
        "run_out_depth": 4,
        "run_partial_ok": False,
        "mcp_servers": (),
    }
    values.update({k: v for k, v in merged.items() if k in values})
    values["notes_dir"] = Path(values["notes_dir"]).expanduser()
    values["skills_dir"] = Path(values["skills_dir"]).expanduser()
    values["memory_dir"] = Path(values["memory_dir"]).expanduser()

    if not values["api_key"] and profile.key_env is not None:
        aus_profil = environment.get(profile.key_env, "")
        if not aus_profil:
            raise ConfigError(
                f"Kein Schlüssel für das Profil {name!r}. Setze {profile.key_env} "
                f"oder OPENAI_API_KEY (OPENAI_API_KEY hat Vorrang)."
            )
        values["api_key"] = aus_profil

    _check_a2a_host(str(values["a2a_host"]), str(values["a2a_token"]))
    return _build(values)


def _check_a2a_host(host: str, token: str) -> None:
    """Require a token for a non-local bind (R65)."""
    lokal = host in {"127.0.0.1", "localhost", "::1"}
    if not lokal and not token:
        raise ConfigError(
            f"a2a.host {host!r} ist nicht lokal. Setze SKILLAGENT_A2A_TOKEN, "
            f"sonst wäre der Dienst ohne Anmeldung erreichbar."
        )


def _build(values: dict[str, Any]) -> AgentConfig:
    """Construct the frozen config from the merged values."""
    peers = values["a2a_peers"]
    return AgentConfig(
        profile=str(values["profile"]),
        base_url=str(values["base_url"]),
        api_key=str(values["api_key"]),
        model=str(values["model"]),
        max_tokens=int(values["max_tokens"]),
        max_turns=int(values["max_turns"]),
        temperature=float(values["temperature"]),
        notes_dir=Path(values["notes_dir"]),
        skills_dir=Path(values["skills_dir"]),
        memory_dir=Path(values["memory_dir"]),
        wiki_index_budget=int(values["wiki_index_budget"]),
        a2a_name=str(values["a2a_name"]),
        a2a_description=str(values["a2a_description"]),
        a2a_host=str(values["a2a_host"]),
        a2a_port=int(values["a2a_port"]),
        a2a_rpc_path=str(values["a2a_rpc_path"]),
        a2a_token=str(values["a2a_token"]),
        a2a_task_deadline_s=float(values["a2a_task_deadline_s"]),
        a2a_max_body_bytes=int(values["a2a_max_body_bytes"]),
        a2a_peers=tuple(peers),
        api_jwt_secret=str(values["api_jwt_secret"]),
        api_jwt_subjects=tuple(values["api_jwt_subjects"]),
        api_jwt_ttl_s=int(values["api_jwt_ttl_s"]),
        api_max_concurrent_runs=int(values["api_max_concurrent_runs"]),
        api_max_queued_requests=int(values["api_max_queued_requests"]),
        api_queue_wait_s=float(values["api_queue_wait_s"]),
        api_max_body_bytes=int(values["api_max_body_bytes"]),
        api_run_deadline_s=float(values["api_run_deadline_s"]),
        api_stream_ping_s=float(values["api_stream_ping_s"]),
        api_allowed_hosts=tuple(values["api_allowed_hosts"]),
        api_hide_details=bool(values["api_hide_details"]),
        run_enabled=bool(values["run_enabled"]),
        run_image=str(values["run_image"]),
        run_programs=tuple(values["run_programs"]),
        run_timeout_s=float(values["run_timeout_s"]),
        run_queue_deadline_s=float(values["run_queue_deadline_s"]),
        run_budget_s=float(values["run_budget_s"]),
        run_max_output_bytes=int(values["run_max_output_bytes"]),
        run_max_parallel=int(values["run_max_parallel"]),
        run_out_dir=Path(values["run_out_dir"]).expanduser(),
        run_out_max_bytes=int(values["run_out_max_bytes"]),
        run_out_max_files=int(values["run_out_max_files"]),
        run_out_depth=int(values["run_out_depth"]),
        run_partial_ok=bool(values["run_partial_ok"]),
        mcp_servers=tuple(values["mcp_servers"]),
    )


def with_overrides(config: AgentConfig, **changes: Any) -> AgentConfig:
    """Return a copy with individual fields replaced."""
    return replace(config, **changes)
