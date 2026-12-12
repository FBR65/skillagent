#!/usr/bin/env bash
# Hand-written mutants for ST1 (SPEC §13): each mutant must be killed by the suite.
set -u
cd "$(dirname "$0")/.." || exit 1

run_mutant() {
    local name="$1" file="$2" old="$3" new="$4"
    if ! git ls-files --error-unmatch "$file" >/dev/null 2>&1; then
        echo "FEHLER  $name (Datei ist nicht versioniert, Wiederherstellung waere unmoeglich)"
        return 1
    fi
    cp "$file" "/tmp/mut_restore_$$.bak"
    python3 - "$file" "$old" "$new" <<'PY'
import sys, pathlib
path, old, new = sys.argv[1], sys.argv[2], sys.argv[3]
p = pathlib.Path(path)
text = p.read_text(encoding="utf-8")
if text.count(old) != 1:
    print(f"ANKER FEHLT ({text.count(old)}x): {old[:60]}")
    raise SystemExit(3)
p.write_text(text.replace(old, new), encoding="utf-8")
PY
    if [ $? -ne 0 ]; then
        echo "FEHLER  $name (Anker nicht eindeutig)"
        git checkout -- "$file"
        return
    fi
    timeout 180 uv run pytest -q -x >/tmp/mut_$$.log 2>&1
    local stand=$?
    if [ $stand -eq 124 ]; then
        # Ein Haenger ist kein Urteil: die Testreihenfolge ist zufaellig, unter Last kann ein
        # blockierter Faden den Lauf in die Zeitgrenze ziehen. Ein zweiter Lauf ohne Zufall und
        # ohne Nebenlaeufigkeit entscheidet, ob der Mutant lebt oder der Pruefstand haengt.
        timeout 240 uv run pytest -q -x -p no:randomly >/tmp/mut_$$.log 2>&1
        stand=$?
        if [ $stand -ne 124 ]; then
            echo "HAENGT     $name (erster Lauf in der Zeitgrenze, zweiter Lauf entscheidet)"
        fi
    fi
    if [ $stand -eq 124 ]; then
        echo "HAENGT     $name (Pruefung lief in die Zeitgrenze; Test muss kuerzer greifen)"
    elif [ $stand -eq 0 ]; then
        echo "UEBERLEBT  $name"
    else
        echo "GETOETET   $name  ($(grep -cE '^(FAILED|ERROR)' /tmp/mut_$$.log) Tests)"
    fi
    cp "/tmp/mut_restore_$$.bak" "$file"
    rm -f /tmp/mut_$$.log "/tmp/mut_restore_$$.bak"
}

# Bei Abbruch (Ctrl-C, Timeout) die zuletzt angefasste Datei wiederherstellen.
trap 'echo "ABBRUCH: Datei wird wiederhergestellt"; git checkout -- . 2>/dev/null; exit 130' INT TERM

# Vor dem Lauf: Arbeitsbaum muss sauber sein, sonst ueberschreibt `git checkout`
# eigene Aenderungen. Nach dem Lauf: `git status --porcelain` muss leer sein.
if [ -n "$(git status --porcelain)" ]; then
    echo "ABBRUCH: Arbeitsbaum ist nicht sauber. Erst committen, dann mutieren."
    exit 1
fi

run_mutant "M1 Freigabe-Kontrolle entfernt" src/skillagent/tools.py \
    'if entry.writes and not self._approved(entry, args):' 'if False and entry.writes:'
run_mutant "M2 Pfadschutz entfernt" src/skillagent/builtin.py \
    'sicher = Path(name).name' 'sicher = name'
run_mutant "M3 Verweisregel aufgeweicht" src/skillagent/wiki.py \
    'if neu and bekannt and not links:' 'if False:'
run_mutant "M4 Schrittgrenze erhoeht" src/skillagent/loop.py \
    'for _schritt in range(self.config.max_turns):' 'for _schritt in range(self.config.max_turns + 1):'
run_mutant "M5 Praezedenz vertauscht" src/skillagent/config.py \
    'layers.extend([layer_toml, layer_env, layer_cli])' 'layers.extend([layer_env, layer_toml, layer_cli])'
run_mutant "M6 Argumentpruefung entfernt" src/skillagent/tools.py \
    'if fehlend:' 'if False:'
run_mutant "M7 Index-Budget ignoriert" src/skillagent/wiki.py \
    'if len(text) <= self.index_budget:' 'if True:'
run_mutant "M8 Skill-Hinweis ohne Grenze" src/skillagent/skills.py \
    '            if len(treffer) >= limit:' '            if False:'
run_mutant "M9 Warnzeile fuer gefaehrliche Skills entfernt" src/skillagent/skills.py \
    'if skill.dangerous or skill.requires_review:' 'if False:'
run_mutant "M10 Pflichtabschnitte nicht geprueft" src/skillagent/skills.py \
    '    if fehlend:' '    if False:'
run_mutant "M11 kaputte SKILL.md bricht Korpus ab" src/skillagent/skills.py \
    '                continue
            self._skills[skill.name] = skill' '                raise
            self._skills[skill.name] = skill'
run_mutant "M12 Sync ignoriert lokale Aenderungen" src/skillagent/skills.py \
    '    if status.strip():' '    if False:'
run_mutant "M13 zweiter skill_load liefert den Text erneut" src/skillagent/skills.py \
    '        if name in bereits_geladen:' '        if False:'

if [ -n "$(git status --porcelain)" ]; then
    echo "WARNUNG: Arbeitsbaum nach dem Lauf nicht sauber"
    git status --porcelain
fi
run_mutant "M14 Mcp-Name fehlt" src/skillagent/mcp_client.py \
    '        if name is not None:
            headers["Mcp-Name"] = name' '        if False:
            headers["Mcp-Name"] = name'
run_mutant "M15 Protocol-Version fehlt in _meta" src/skillagent/mcp_client.py \
    '            META_VERSION: PROTOCOL_VERSION,' '            META_VERSION: "",'
run_mutant "M16 Revision wird nicht geprueft" src/skillagent/mcp_client.py \
    '        bekannt = [v for v in versionen if v in KNOWN_VERSIONS]' '        bekannt = versionen'
run_mutant "M17 input_required gilt als Erfolg" src/skillagent/mcp_client.py \
    '        if art == "input_required":' '        if False:'
run_mutant "M18 Werkzeugname ohne Serverpraefix" src/skillagent/mcp_client.py \
    '    sauber = "".join(c if c.isalnum() else "_" for c in f"mcp_{server}_{remote}".lower())' '    sauber = "".join(c if c.isalnum() else "_" for c in f"{remote}".lower())'
run_mutant "M19 A2A-Version wird nicht geprueft" src/skillagent/a2a_server.py \
    '        if version not in SUPPORTED_VERSIONS:' '        if False:'
run_mutant "M20 Rumpfgrenze ignoriert" src/skillagent/a2a_server.py \
    '        if len(roh) > self.config.a2a_max_body_bytes:' '        if False:'
run_mutant "M21 Token nicht geprueft" src/skillagent/a2a_server.py \
    '        if self.config.a2a_token and not _token_ok(request, self.config.a2a_token):' '        if False:'
run_mutant "M22 abgeschlossene Aufgabe nimmt Nachricht an" src/skillagent/a2a_server.py \
    '            if vorhanden.state in TERMINAL_STATES:' '            if False:'
run_mutant "M23 contextId-Konflikt erlaubt" src/skillagent/a2a_server.py \
    '            if context_id and context_id != vorhanden.context_id:' '            if False:'
run_mutant "M24 Sperre je Sitzung entfernt" src/skillagent/a2a_server.py \
    '        with self._lock(context_id):' '        if True:'
run_mutant "M25 offene Aufgaben ueberleben den Neustart" src/skillagent/a2a_tasks.py \
    '        offen = [t for t in self._tasks.values() if t.state not in TERMINAL_STATES]' '        offen = []'
run_mutant "M26 Paginierung ohne Cursor" src/skillagent/a2a_tasks.py \
    '        token = str(naechste) if naechste < len(sortiert) else ""' '        token = ""'
run_mutant "M27 Partnerliste ignoriert" src/skillagent/a2a_client.py \
    '    if not peers:
        return host in {"127.0.0.1", "localhost", "::1"}' '    if not peers:
        return True'
run_mutant "M28 Client prueft ProtocolVersion nicht" src/skillagent/a2a_client.py \
    '        if A2A_VERSION not in versionen:' '        if False:'
run_mutant "M29 memory_write schreibt ueber MCP" src/skillagent/mcp_server.py \
    '        del page, text, links  # bewusst nicht verwendet: fail closed (N4, RIS9)
        return PENDING_APPROVAL' '        speicher.write(page, text, links=list(links or []))
        return "Seite geschrieben."'
run_mutant "M30 Cache-Hinweis entfernt" src/skillagent/mcp_server.py \
    '            "tools/list": CacheHint(ttl_ms=0, scope="private"),' '            "tools/listx": CacheHint(ttl_ms=0, scope="private"),'
run_mutant "M31 unbekannter Skill ohne Hinweis" src/skillagent/mcp_server.py \
    '            return f"Unbekannter Skill: {name}. Vorhanden: {vorhanden}. Rufe skill_list auf."' '            return ""'
run_mutant "M32 Streaming ohne Flag erlaubt" src/skillagent/a2a_server.py \
    '        if not self.streaming:
            return _error(
                kennung, -32004, "SendStreamingMessage wird nicht angeboten (streaming: false)"
            )' '        if False:
            pass'
run_mutant "M33 Subscribe im Endzustand erlaubt" src/skillagent/a2a_server.py \
    '        if aufgabe.state in TERMINAL_STATES:
            return _error(
                kennung,
                -32004,' '        if False:
            return _error(
                kennung,
                -32004,'
run_mutant "M34 erster Stream-Stand ist der Endstand" src/skillagent/a2a_server.py \
    '        erster_stand = aufgabe.to_json()  # vor dem Agentenlauf festhalten (R70)' '        erster_stand = {}'
run_mutant "M35 Kartenname ist der Host" src/skillagent/a2a_server.py \
    '            "name": self.config.a2a_name,' '            "name": self.config.a2a_host,'
run_mutant "M36 Erstes Stream-Ereignis fehlt" src/skillagent/a2a_server.py \
    '        yield sende({"task": first_doc})' '        pass'
run_mutant "M37 JWT ohne Ablaufpruefung" src/skillagent/api.py \
    '        daten = jwt.decode(token, secret, algorithms=["HS256"], options={"require": ["exp"]})' \
    '        daten = jwt.decode(token, secret, algorithms=["HS256"], options={"verify_exp": False})'
run_mutant "M38 Sitzung ohne sub" src/skillagent/api.py \
    '    sub_teil = _clean(sub)[:16] or "anon"' '    sub_teil = "anon"'
run_mutant "M39 fremde Werkzeuge werden durchgereicht" src/skillagent/api.py \
    '        for verboten in ("tools", "tool_choice", "functions"):' '        for verboten in ():'
run_mutant "M40 Host-Pruefung aus" src/skillagent/api.py \
    '        if not _host_erlaubt(host, erlaubt):' '        if False:'
run_mutant "M41 Strom ohne stream-Flag" src/skillagent/llm.py \
    '        body["stream"] = True' '        body["stream"] = False'
run_mutant "M42 Werkzeugargumente nicht zusammengesetzt" src/skillagent/llm.py \
    '                    platz["arguments"] += str(funktion.get("arguments") or "")' '                    platz["arguments"] = str(funktion.get("arguments") or "")'
run_mutant "M43 Abbruch mitten im Zug wird ignoriert" src/skillagent/loop.py \
    '            if abort is not None and abort.is_set():' '            if False:'
run_mutant "M44 Frist wird nicht geprueft" src/skillagent/loop.py \
    '            if deadline is not None and time.monotonic() > deadline:' '            if False:'
run_mutant "M45 Sitzungsname ohne Hash (Kollision)" src/skillagent/api.py \
    '    kennung = hashlib.sha256(sub.encode("utf-8")).hexdigest()[:6]' '    kennung = "0" * 6'
run_mutant "M46 Wiki ohne Schreibsperre" src/skillagent/wiki.py \
    '        with SCHREIBSPERRE:
            return fn(self, *args, **kwargs)' '        return fn(self, *args, **kwargs)'
run_mutant "M47 keine Lebenszeichen im Strom" src/skillagent/api.py \
    '                    yield ": ping\n\n"' '                    pass'
run_mutant "M48 kein Retry-After bei 429" src/skillagent/api.py \
    '        kopf = {"Retry-After": "5"} if exc.status == 429 else None' '        kopf = None'
run_mutant "M49 Warteschlange unbegrenzt" src/skillagent/api.py \
    '            if self.waiting >= self.config.api_max_queued_requests:' '            if False:'
run_mutant "M50 /health verraet das Modell immer" src/skillagent/api.py \
    '        if config.api_hide_details or not _ist_lokal(config.a2a_host):' '        if False:'
run_mutant "M51 Host-Platzhalter gilt nicht" src/skillagent/api.py \
    '        if not e_port or e_port == "*" or e_port == port:' '        if not e_port or e_port == port:'
run_mutant "M52 Fassade ohne role-Chunk" src/skillagent/api.py \
    '                            {"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}' '                            {"index": 0, "delta": {}, "finish_reason": None}'
run_mutant "M53 Fehler nach erstem Byte wird verschluckt" src/skillagent/api.py \
    '                if art_ereignis == "fehler":' '                if False:'
run_mutant "M54 A2A-Lebenszeichen fehlen" src/skillagent/a2a_server.py \
    '            if time.monotonic() >= naechstes_ping:' '            if False:'
run_mutant "M55 Erkennung folgt dem Ordnernamen" src/skillagent/skills.py \
    '    if fehlend:' '    if False:'
run_mutant "M56 Namensregel aus" src/skillagent/skills.py \
    '    if not NAME_RULES.match(name):' '    if False:'
run_mutant "M57 Beschreibungsgrenze aus" src/skillagent/skills.py \
    '    if len(beschreibung) > 1024:' '    if False:'
run_mutant "M58 keine Woerter aus der Beschreibung" src/skillagent/skills.py \
    '        words=_woerter(f"{name} {beschreibung}"),' '        words=[],'
run_mutant "M59 Hinweis auf scripts fehlt" src/skillagent/skills.py \
    '        if skill.has_scripts:' '        if False:'
run_mutant "M60 Katalog ohne Format" src/skillagent/skills.py \
    '            zeilen.append(f"{name} — {skill.format} — scripts: {programme} — {skill.description}")' \
    '            zeilen.append(f"{name} — {skill.description}")'
run_mutant "M61 Fuellwoerter wieder erlaubt" src/skillagent/skills.py \
    '    woerter = [w for w in roh if len(w) >= 3 and w not in FUELLWOERTER and not w.isdigit()]' \
    '    woerter = [w for w in roh if len(w) >= 3 and not w.isdigit()]'
run_mutant "M62 kein s-Abgleich" src/skillagent/skills.py \
    '    return wort.endswith("s") and len(wort) > 3 and wort[:-1] in suche' '    return False'
run_mutant "M63 Sandbox ohne Netzabschaltung" src/skillagent/sandbox.py \
    '        "--network",
        "none",' '        "--network",
        "host",'
run_mutant "M64 Skill schreibbar montiert" src/skillagent/sandbox.py \
    '        f"{Path(skill_dir).resolve()}:{CONTAINER_SKILL}:ro",' '        f"{Path(skill_dir).resolve()}:{CONTAINER_SKILL}:rw",'
run_mutant "M65 Programm-Erlaubnisliste aus" src/skillagent/sandbox.py \
    '        if program not in self.policy.programs:' '        if False:'
run_mutant "M66 Pfadpruefung der Ausgabe aus" src/skillagent/sandbox.py \
    '        grund = _pruefe_pfad(arbeitsordner, relativ, depth=self.policy.out_depth)' '        grund = None'
run_mutant "M67 Groessengrenze der Ausgabe aus" src/skillagent/sandbox.py \
    '            if grund is None and pfad.stat().st_size > self.policy.out_max_bytes:' '            if False:'
run_mutant "M68 Symlink-Pruefung aus" src/skillagent/sandbox.py \
    '            if grund is None and pfad.is_symlink():' '            if False:'
run_mutant "M69 Teiluebernahme immer" src/skillagent/sandbox.py \
    '        if rejected and not self.policy.partial_ok:' '        if False:'
run_mutant "M70 Ausgabegrenze ignoriert" src/skillagent/sandbox.py \
    '    if len(text) <= grenze:
        return text' '    if True:
        return text'
run_mutant "M71 Budget ignoriert" src/skillagent/sandbox.py \
    '            return verbraucht < self.policy.budget_s' '            return True'
run_mutant "M72 Nebenlaeufigkeit unbegrenzt" src/skillagent/sandbox.py \
    '        if not self._slots.acquire(timeout=self.policy.queue_deadline_s):' '        if False:'
run_mutant "M73 run_skill_script ohne Freigabe" src/skillagent/sandbox.py \
    '        writes=True,' '        writes=False,'
# M74 hieß früher "Protokoll speichert Argumente" und überlebte: `ToolLogger` schreibt nur einen
# Hash der Argumente, also ist jede Änderung am Argumentinhalt im Protokoll unsichtbar (äquivalenter
# Mutant). Ersetzt durch einen Mutanten, der das Protokoll ganz abschaltet — das ist beobachtbar.
run_mutant "M74 Protokoll wird nicht geschrieben" src/skillagent/sandbox.py \
    '        if self._logger is None:' '        if True:'
run_mutant "M75 Werkzeug nur bei fehlender Freigabe" src/skillagent/cli.py \
    '    if config.run_enabled and config.run_image:' '    if False:'
run_mutant "M76 Transportpruefung aus" src/skillagent/mcp_client.py \
    '        if config.transport not in {"stdio", "http", "sse"}:' '        if False:'
run_mutant "M77 Anmeldekopf fehlt" src/skillagent/mcp_client.py \
    '        headers.update(self._auth_headers())' '        pass'
run_mutant "M78 Sitzung wird nicht gesendet" src/skillagent/mcp_client.py \
    '        if self._session:
            headers["Mcp-Session-Id"] = self._session' '        if False:
            headers["Mcp-Session-Id"] = self._session'
run_mutant "M79 404 baut keine Sitzung neu" src/skillagent/mcp_client.py \
    '        if response.status_code == 404 and self._session:' '        if False:'
run_mutant "M80 Faehigkeiten werden nicht geprueft" src/skillagent/mcp_client.py \
    '        if faehigkeit not in self._caps:' '        if False:'
run_mutant "M81 unbekannte Revision wird angenommen" src/skillagent/mcp_client.py \
    '        if not bekannt and versionen:' '        if False:'
run_mutant "M82 SSE-Endpunkt wird nicht gelesen" src/skillagent/mcp_client.py \
    '        if self.config.transport != "sse" or self._endpoint or self._http is None:' '        if True:'
run_mutant "M83 Bearer ohne Schluesselpruefung" src/skillagent/mcp_auth.py \
    '    token = env.get(token_env) or os.environ.get(token_env, "")
    if not token:' '    token = env.get(token_env) or os.environ.get(token_env, "")
    if False:'
run_mutant "M84 OAuth-Fehler nennt das Geheimnis" src/skillagent/mcp_auth.py \
    '            f"client_secret; der Wert erscheint nie in einer Meldung."' '            f"client_secret={daten.get(chr(99)+chr(108)+chr(105)+chr(101)+chr(110)+chr(116)+chr(95)+chr(115)+chr(101)+chr(99)+chr(114)+chr(101)+chr(116))}."'
run_mutant "M85 Tokenablauf ignoriert" src/skillagent/mcp_auth.py \
    '        if gueltig_bis and gueltig_bis < time.time():' '        if False:'
run_mutant "M86 Matrix ohne echten Aufruf" scripts/mcp_matrix.py \
    '            text = client.call_tool(server.tool, dict(server.arguments))' '            text = "ok"'
run_mutant "M87 Sperre wird nicht gesetzt" src/skillagent/lock.py \
    '            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)' '            pass'
# M88 hieß "Sperre wird nicht freigegeben" und überlebte: `os.close` gibt eine flock-Sperre
# ohnehin frei, das explizite LOCK_UN ist damit nicht beobachtbar. Ersetzt durch "Datei bleibt
# offen", was die Sperre wirklich hält.
# Beobachtbar ist nur der Zustand: bleibt `_handle` gesetzt, greift ein zweites `release` auf
# eine geschlossene Datei zu. Das ist der Mutant, der wirklich etwas ändert.
run_mutant "M88 release merkt sich den Zustand nicht" src/skillagent/lock.py \
    '        self._handle = None' '        pass'
run_mutant "M89 serve startet ohne Sperre" src/skillagent/cli.py \
    '    try:
        sperre = MemoryLock(config.memory_dir)
        sperre.acquire()
    except LockError as fehler:
        print(str(fehler), file=sys.stderr)
        return 1' '    sperre = None'
run_mutant "M90 Aufgabenfrist wird ignoriert" src/skillagent/a2a_server.py \
    '            if time.time() > aufgabe_frist:' '            if False:'
run_mutant "M91 Index-Kuerzung bleibt stumm" src/skillagent/wiki.py \
    '        gekuerzt.append(INDEX_GEKUERZT.format(anzahl=len(text.splitlines()) - len(gekuerzt)))' '        pass'
run_mutant "M92 Warteschlange nutzt die Laufzeit als Frist" src/skillagent/sandbox.py \
    '        if not self._slots.acquire(timeout=self.policy.queue_deadline_s):' '        if not self._slots.acquire(timeout=self.policy.timeout_s):'
