# Pluginy, skille i agenci Claude Code w FlatFlow

> **Stan na:** 2026-12-22. Zestaw przeniesiony z `Imponderium/.claude/agents-and-plugins.md`.
> Konfigurację Kiro opisuje `.kiro/steering/kiro-config.md`.

## 1. Pluginy projektu (`.claude/settings.json` → `enabledPlugins`)

Audyty bezpieczeństwa z marketplace'u `trailofbits` (GitHub: `trailofbits/skills`). Nie mają hooków ani
serwerów MCP: działają dopiero po wywołaniu.

| Plugin | Wersja | Wywołanie | Do czego |
|---|---|---|---|
| `insecure-defaults` | 2.0.3 | `/insecure-defaults:audit` | Niebezpieczne ustawienia domyślne: zapasowe sekrety, tryb debug, uprawnienia, słaba kryptografia |
| `sharp-edges` | 1.1.3 | `/sharp-edges:sharp-edges` | API i konfiguracja, których łatwo użyć niebezpiecznie |
| `differential-review` | 1.1.4 | `/differential-review:diff-review` | Przegląd bezpieczeństwa zmian (diff, commit, PR) |
| `supply-chain-risk-auditor` | 2.0.4 | `/supply-chain-risk-auditor:supply-chain-risk-auditor` | Ryzyko w zależnościach |
| `audit-context-building` | 2.0.2 | `/audit-context-building:audit-context-building` | Zrozumienie kodu przed audytem bezpieczeństwa |

- `insecure-defaults` i `audit-context-building` używają silnika `Workflow` (wielu subagentów), więc
  zużywają wyraźnie więcej limitu niż zwykły skill.
- `supply-chain-risk-auditor` wysyła nazwy i wersje pakietów do publicznych rejestrów (OSV, npm, PyPI,
  deps.dev, OpenSSF Scorecard, GitHub). Jeśli jest `gh`, używa jego tokenu do zapytań do GitHuba.

Projektowanie interfejsu:

| Plugin | Wersja | Marketplace | Do czego |
|---|---|---|---|
| `frontend-design` | 1.1.1 | `claude-plugins-official` | Kierunek estetyczny, unikanie „AI slopu” |
| `ui-ux-pro-max` | 2.15.0 | `ui-ux-pro-max-skill` (GitHub: `nextlevelbuilder/ui-ux-pro-max-skill`) | Lokalna baza stylów, zasad UX i wskazówek dla Vue |

- Tokeny kolorów, fonty i Light Mode z `CLAUDE.md` §3 pkt 7 mają pierwszeństwo przed ich propozycjami.
  Google Fonts nie zadziałają: CSP (`backend/config/settings.py`) dopuszcza tylko własne fonty i obrazy.
- `ui-ux-pro-max` wnosi też 6 skilli, których nie używamy (`design`, `design-system`, `brand`, `slides`,
  `banner-design`, `ui-styling`). `design` generuje grafikę przez zewnętrzne API i wymaga do tego osobnych
  kluczy; nie podawaj ich bez potrzeby.

## 2. Skille i agent projektu (w gicie)

| Nazwa | Gdzie | Do czego |
|---|---|---|
| `/review-ff` | `.claude/skills/review-ff/` | Przegląd zmian po implementacji; odpowiednik `/review-im` |
| `review-ff` (agent) | `.claude/agents/review-ff.md` | Recenzent read-only; kryteria czyta z `.kiro/prompts/flatflow-review.md` |
| `/owasp-security` | `.claude/skills/owasp-security/` | OWASP Top 10:2025, ASVS 5.0, LLM i Agentic 2026; kopia bez zmian |
| `/diagnose` | `.claude/skills/diagnose/` | Diagnoza serwera przez SSH, tylko odczyt |
| `/web-design-guidelines` | `.claude/skills/web-design-guidelines/` | Audyt dostępności i UX przed deployem; kopia z `vercel-labs/agent-skills`, reguły zapisane lokalnie |

Hooki Claude Code (`.claude/hooks/`): `graphify-ensure.cjs` (start sesji), `graphify-nudge.cjs` (przed
wyszukiwaniem i czytaniem plików).

Hooki gita: graf kodu (`scripts/git-hooks/pre-commit`) oraz framework `pre-commit` z ruff i gitleaks
(`.pre-commit-config.yaml`). Wersję ruff trzymaj tam taką samą jak w `backend/requirements-dev.txt`,
inaczej hook może odrzucić kod, który przechodzi bramkę.

### Serwery MCP (`.mcp.json`)

| Serwer | Pakiet | Do czego | Uwagi |
|---|---|---|---|
| `shadcn-vue` | `shadcn-vue@2.9.0` | Podgląd komponentów i przykładów | Źródło wzorców dla własnych `Ui*`. `init` i `add` zmieniają `main.css` i zależności: tylko po zgodzie |
| `pixabay` | `@hanoak/pixabay-mcp-server@1.0.1` | Darmowe zdjęcia | Wymaga `PIXABAY_API_KEY`. Do pobrania użyj `largeImageURL` z `pixabay_get_image` (do 1280 px) i zapisz plik w repo: stałych linków zabrania Pixabay, a obce adresy blokuje CSP |
| `iconify` | `iconify-mcp-server@1.0.4` | Ikony SVG | Najpierw `@lucide/vue`; przed użyciem sprawdź licencję zestawu ikon |
| `playwright` | `@playwright/mcp@0.0.88` | Oglądanie widoków na 1440 px i 390 px | Używa zainstalowanego Chrome, profil tymczasowy (`--isolated`); pliki robocze w `.playwright-mcp/` (poza gitem) |

- Wersje są przypięte celowo: `@latest` pobierałby przy starcie nowy, niesprawdzony kod. Aktualizacja:
  sprawdź zmiany, podnieś numer w `.mcp.json` i w tej tabeli.
- Claude Code pyta o zgodę na serwery projektu przy pierwszym uruchomieniu. Stan: `/mcp`.
- **Klucz Pixabay** (darmowy, po zalogowaniu na <https://pixabay.com/api/docs/>) ustaw w swoim terminalu, nie w repo
  ani w czacie: `setx PIXABAY_API_KEY "<klucz>"`, potem nowy terminal. Bez klucza serwer `pixabay` się nie uruchomi,
  pozostałe działają.
- Plugin `playwright@anthropic-plugin-directory` zostaw wyłączony: dubluje serwer z `.mcp.json`.

## 3. Nowe urządzenie

Skille, agent i hooki przychodzą z repozytorium. Pluginy doinstaluj raz (Git Bash, korzeń repo):

```bash
claude plugin marketplace add trailofbits/skills
for p in insecure-defaults sharp-edges differential-review supply-chain-risk-auditor audit-context-building; do
  claude plugin install "$p@trailofbits" --scope project
done
claude plugin marketplace add nextlevelbuilder/ui-ux-pro-max-skill
claude plugin install ui-ux-pro-max@ui-ux-pro-max-skill --scope project
claude plugin install frontend-design@claude-plugins-official --scope project
claude plugin list
```

Graphify, hooki gita i skanery (wymagają `uv`, Node i gotowego `backend/.venv`):

```bash
uv tool install graphifyy==0.9.50
node .claude/hooks/graphify-ensure.cjs --plain                     # najpierw hook grafu
backend/.venv/Scripts/python.exe -m pre_commit install --install-hooks   # potem ruff + gitleaks (kilka minut)
uv tool install --python 3.13 git+https://github.com/NVIDIA/skillspector.git
npm i -g snyk && snyk auth                                         # logowanie w przeglądarce
```

Skill `graphify` (0.9.50) jest globalny (`~/.claude/skills/graphify`), szczegóły: `GRAPHIFY.md`.
Po instalacji uruchom nową sesję albo `/reload-plugins`.

## 4. Czego nie przeniesiono z Imponderium

- `obsidian-*`, `json-canvas`: FlatFlow nie ma skarbca Obsidian.
- Agenci `base-im`, `backend-im`, `frontend-im` i hook `block-env-edit.cjs`: to nie pluginy ani skille,
  a agenci opisują reguły Imponderium.
- Pluginy globalne (`~/.claude/settings.json`): są wspólne dla wszystkich projektów na tym komputerze.

## 5. Audyt skilli i pluginów (SkillSpector i Snyk)

Kiedy: **przed** instalacją czegokolwiek z zewnątrz i po każdej zmianie w `.claude/skills/`.
Kolejność: przeczytaj kod (skrypty, hooki, serwery MCP) → SkillSpector → Snyk. Wynik obu narzędzi to
wskazówka, nie dowód: każde zgłoszenie sprawdź w pliku. Zależności i kod aplikacji sprawdza
`bash scripts/audit.sh`, nie te skanery.

| | SkillSpector | Snyk Agent Scan |
|---|---|---|
| Co to jest | Skaner skilli NVIDIA, reguły i wzorce | Skaner agentów, serwerów MCP i skilli w CLI Snyk (`snyk agent-scan`, eksperymentalny) |
| Gdzie działa | Lokalnie (z `--no-llm`) | **W chmurze**: treść skilli trafia do Snyka, sekrety są maskowane |
| Szuka | Prompt injection, niebezpieczne polecenia, wysyłanie danych, uprawnienia | Prompt injection, złośliwy kod, podejrzane adresy pobierania, sekrety |
| Limit | Brak | Dzienny na darmowym koncie |

### SkillSpector

```bash
PYTHONUTF8=1 skillspector scan .claude/skills/<nazwa> --no-llm --format json > "$TEMP/skillspector.json"
```

- Bez `--no-llm` wysyła treść plików do dostawcy LLM.
- Czytaj `risk_assessment.recommendation`: kod wyjścia 1 jest tylko dla `DO_NOT_INSTALL`, a `CAUTION`
  kończy się kodem 0, tak jak `SAFE`.
- Materiały o bezpieczeństwie dają fałszywe alarmy, bo zawierają przykłady ataków (`rm -rf /`,
  `/etc/passwd`). Skan 2026-12-22, zgłoszenia przejrzane, bez realnych zagrożeń:
  `review-ff`, `diagnose`, `differential-review` → `SAFE`; `insecure-defaults`,
  `audit-context-building` → `CAUTION`; `owasp-security`, `sharp-edges`,
  `supply-chain-risk-auditor` → `DO_NOT_INSTALL`.
- Narzędzia UI, skan 2026-12-22: `frontend-design`, `web-design-guidelines` → `SAFE`; `@hanoak/pixabay-mcp-server`
  → `CAUTION` za nieprzypięte `npx` w README i zakresy wersji w `package.json` (kod przeczytany: łączy się
  tylko z `pixabay.com/api`). W `ui-ux-pro-max` najwyższy wynik ma nieużywany skill `design`
  (zewnętrzne API). Główny skill `ui-ux-pro-max` skanuj bez katalogu `data/` (z nim skan nie kończy się w
  kilka minut): `DO_NOT_INSTALL` wynika z niepełnego odczytu długiego pliku, a skrypty nie używają modułów
  sieciowych. Kodu `shadcn-vue` i `@playwright/mcp` nie przeglądano: to oficjalne pakiety autorów.

### Snyk Agent Scan

CLI Snyk to samodzielny program z npm. Nie zależy od Gemini ani Antigravity i działa w każdym terminalu.

```bash
# 1. Skan (zawsze ze ścieżką)
snyk agent-scan --experimental --no-upload --json "$(pwd -W)/.claude/skills" > "$TEMP/snyk-skills.json"

# 2. Odczyt wyniku: liczy się tylko „OK”; puste {} przy skillu = brak zgłoszeń
node -e "for (const p of JSON.parse(require('fs').readFileSync(process.argv[1])).scan_path_responses) { console.log(p.error ? 'NIEWAZNY' : 'OK', p.path, p.error?.message ?? ''); for (const s of p.skill_risks ?? []) console.log('  ', s.name, JSON.stringify(s.risk_indexes)) }" "$TEMP/snyk-skills.json"
```

- **Kod wyjścia 0 nie oznacza czystego wyniku.** Po przekroczeniu dziennego limitu polecenie też kończy
  się zerem, a lista zgłoszeń jest pusta. Skan jest ważny tylko bez pola `error` (krok 2).
- **Zawsze podawaj ścieżkę.** Bez niej skanuje konfiguracje agentów na całym komputerze i, żeby odczytać
  narzędzia, uruchamia serwery MCP (w terminalu pyta o zgodę). Nie używaj
  `--dangerously-run-mcp-servers`.
- `--no-upload` wyłącza tylko zapis wyniku w panelu Snyk Evo. Treść i tak jest wysyłana do analizy, więc
  nie skanuj katalogów z danymi lokatorów ani plikami `.env`.
- Obejmuje skille i serwery MCP. `CLAUDE.md`, `.claude/agents/` i hooki przejrzyj ręcznie.
- Limit jest mały, więc skanuj cały katalog `.claude/skills` jednym poleceniem.
- Dokumentacja: <https://github.com/snyk/agent-scan>.
