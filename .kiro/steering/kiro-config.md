---
inclusion: manual
---

# Konfiguracja Kiro w FlatFlow

Przeczytaj przed tworzeniem lub zmianą czegokolwiek w `.kiro/` (steering, specs, agenci, prompty,
skille, hooki) albo przed propozycją zmian w uprawnieniach. Zachowanie silnika przeniesione z
projektu candi (`C:\Users\zrogjac\PROJECTS\candi\.kiro\steering\kiro-config.md`), zweryfikowane
tam na kiro-cli 3.8.2 / silnik V3 (grudzień 2026). Po aktualizacji CLI zweryfikuj ponownie.

## Co jest w `.kiro/`

| Element | Pliki |
|---|---|
| Steering | `steering/*.md` — mapa w `structure.md` |
| Specs etapów | `specs/etap-N-<nazwa>/{requirements,design,tasks}.md` (`workflow.md`) |
| Agent | `agents/flatflow-review.json` + `prompts/flatflow-review.md` (review, tylko odczyt) |
| Skille | `skills/backend-gate` (bramka backendu), `skills/code-review` (delegacja review), `skills/spec-sync` (docx → Markdown) |
| Hook | `hooks/session.json` → `hooks/session_start.ps1` (SessionStart: aktualność kopii specyfikacji, postęp etapu) |

## Steering

| Frontmatter | Zachowanie (V3) |
|---|---|
| brak / `inclusion: always` | ładowany w każdej turze |
| `inclusion: auto` + `name`, `description` | tylko wpis w katalogu `steering::<name>`; model wczytuje go `load_resource` (uprawnienie `skill`) |
| `inclusion: manual` | ani ładowany, ani w katalogu — czytaj narzędziem read |

- Frontmatter musi być pierwszymi bajtami pliku: UTF-8 bez BOM. JSON agenta z BOM-em CLI odrzuca.
  PowerShell 5.1 `Set-Content -Encoding UTF8` dodaje BOM: edytuj narzędziami edytora albo
  `[IO.File]::WriteAllText` z `New-Object System.Text.UTF8Encoding($false)`.
- Agenci własni dziedziczą steering sami: **nie** dodawaj `resources: ["file://.kiro/steering/**"]`
  (wkleja wszystkie pliki w całości, także manual i auto, always podwójnie). Nigdy `file://**/*`.
- Odwołania `#[[file:...]]` nie były weryfikowane: wskazuj pliki ścieżką.

## Agent `flatflow-review`

- Klucze V3: `name` (= nazwa pliku), `description`, `prompt` (`file://../prompts/<name>.md`,
  względem `.kiro/agents/`), `tools`, `welcomeMessage`, `permissions`.
- Uprawnienia: `fs_read` allow, `skill` allow, preset `read-only-shell` (np. `git status` bez pytania);
  brak `fs_write`. Reszta pyta.
- Mapowanie narzędzi na uprawnienia: `read_file`, `list_directory`, `file_search`, `grep_search`,
  `code` → `fs_read`; `fs_write`, `fs_append`, `str_replace`, `delete_file` → `fs_write`;
  `execute_pwsh` → `shell`; `invoke_sub_agent` → `subagent`; `load_resource` → `skill`.
- Dodawaj agenta tylko wtedy, gdy narzędzia, uprawnienia albo model różnią się od domyślnego.
- Nowy plik agenta widać dopiero w nowej sesji kiro-cli (`kiro-cli agent list`).

## Uprawnienia usera (`~/.kiro/settings/permissions.yaml`)

Wspólne dla wszystkich workspace'ów (również candi); deny > ask > allow. Agent nie może tego pliku
zapisać (ochrona `kiro-scope`, tak samo `.kiro/settings/` workspace'u i `.kiroignore`): przygotowuje
treść, a user wkleja.

| Reguła | Skutek w FlatFlow |
|---|---|
| `fs_read` / `fs_write` deny `**/.env`, `**/.env.*` | agent nie czyta ani nie tworzy `backend/.env`, `.env.pytest`, `.env.*.example`: treść podaje w odpowiedzi, plik zapisuje user. Stąd profil testowy w `config/test_profile.py` |
| `fs_write` deny `**/.venv/**`, `**/.git/**` | narzędzia plikowe nie piszą w venv (instalacje idą przez `uv pip` w shellu) |
| `shell` deny `*.env`, `*.env *`, `*.env.*`, … | każda komenda z nazwą pliku `.env` jest blokowana (także `Test-Path .env`); `$env:X` działa |
| `shell` deny `curl`, `wget`, `Invoke-WebRequest`, `irm` | brak pobierania z sieci w shellu; `pip`/`uv` i `git ls-remote` działają |
| `shell` deny `*manage.py run*` | agent nie uruchamia `runserver` |
| `shell` ask `git add/commit/reset/...` | zgodnie z `git.md` |
| `subagent` allow `candi2-review`, `context-gatherer` | `flatflow-review` pyta o zgodę, dopóki user nie dopisze go do tej reguły |
| `skill` allow | auto steering i skille ładują się bez pytania |

Zapisy w `.kiro/agents/` i `.kiro/hooks/` zawsze pytają o zgodę (ścieżki chronione, bez „Always
allow”).

## Hooki

Plik `.kiro/hooks/<id>.json`:

```json
{ "version": "v1",
  "hooks": [{ "name": "...", "trigger": "SessionStart",
              "action": { "type": "command", "command": "powershell -NoProfile -ExecutionPolicy Bypass -File .kiro/hooks/x.ps1" },
              "timeout": 20 }] }
```

- Komenda działa w katalogu workspace'u i dostaje JSON na stdin (`session_id`,
  `hook_event_name`, `cwd`, przy plikach `file_path`).
- Do modelu trafia stdout tylko z `SessionStart`, `UserPromptSubmit`, `PreTaskExec` i triggerów
  kompakcji. Wyjście `PostFileSave` / `PostToolUse` nie dociera do modelu: hook „lint po zapisie”
  może najwyżej cicho poprawić plik, nie zgłosić błędu.
- `session_start.ps1` milczy o specyfikacji, gdy kopia jest aktualna; postęp etapu wypisuje zawsze
  jedną linią.

## LSP (`.kiro/settings/lsp.json`, zapisuje user)

Opcjonalne. W candi działa Pyright przez `node` (globalny `pyright` pod nvm Node 24) i
typescript-language-server z `@vue/typescript-plugin`. Pyright używa `python` z PATH, więc
kiro-cli startuj z aktywnym `backend\.venv`. Bez django-stubs w Pyright część diagnostyk Django to
fałszywe alarmy: wynik `diagnostics` to trop, mypy jest werdyktem.

## Pamięć, workflows, knowledge

- Wiedza projektu idzie do steeringu i `design.md`, nie do pamięci agenta.
- Workflows (`run_workflow`) wyłączone; uruchamiaj tylko na prośbę usera (koszt 2–5× kredytów).
- Bazy knowledge w profilu usera dotyczą candi; FlatFlow ich nie potrzebuje (specyfikacja jest w
  `docs/`).
