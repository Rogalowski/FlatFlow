# Graphify — graf wiedzy o kodzie FlatFlow

[Graphify](https://github.com/safishamsi/graphify) buduje **graf** kodu: węzły to pliki i symbole,
krawędzie to wywołania, importy i referencje, a społeczności to moduły. Claude Code (i Ty) pyta graf
zamiast grepować całe repo. Graf powstaje z AST (tree-sitter), **bez LLM i bez kosztów API**; LLM
nadaje tylko nazwy społecznościom. Graf jest **w gicie**, więc każdy klon ma te same węzły. Układ jest
taki sam jak w projektach forumognia i Imponderium.

## Instalacja

### Nowy komputer / świeży klon

`bash scripts/setup_dev.sh` (Git Bash) robi to w kroku 6. Ręcznie, w korzeniu repo:

```bash
uv tool install graphifyy==0.9.50                # raz na komputer (uv: winget install astral-sh.uv)
graphify --version                               # graphify 0.9.50
node .claude/hooks/graphify-ensure.cjs --plain   # hook pre-commit i sterownik merge w tym klonie
```

Grafu nie trzeba budować: przychodzi z repo. `graphify-ensure.cjs` można uruchamiać wielokrotnie; gdy
wszystko jest na miejscu, nic nie wypisuje. Claude Code uruchamia go sam na początku każdej sesji.

Wszyscy używają wersji **0.9.50** (przypina ją `GRAPHIFY_VER` w `scripts/setup_dev.sh`): inna może
zbudować inny graf.

### Co gdzie jest

| Element | Gdzie | Rola |
|---|---|---|
| Graf | `graphify-out/graph.json`, `.graphify_labels.json`, `.graphify_labels.json.sig` | jedyne pliki `graphify-out/` w gicie; raport, `graph.html`, `manifest.json` i cache są lokalne |
| Zakres grafu | `.graphifyignore` | tylko kod: bez zależności, buildów, `*.md`, `docs/`, `.kiro/`, `.claude/`. Graphify czyta ten plik **zamiast** `.gitignore` |
| Hook git | `scripts/git-hooks/pre-commit` → kopia w `.git/hooks/pre-commit` | przebudowuje graf i dodaje go do commita |
| Sterownik merge | `.gitattributes` (`merge=graphify`) + `git config` | przy merge'u suma obu grafów zamiast konfliktu w JSON-ie |
| Start sesji Claude | `.claude/hooks/graphify-ensure.cjs` | instaluje hook i sterownik, usuwa hooki `post-commit` / `post-checkout` graphify; brak `graph.json` → buduje go w tle |
| Podpowiedź dla Claude | `.claude/hooks/graphify-nudge.cjs` | przed grepem i odczytem kodu: „najpierw `graphify query`” |

## Codzienne użycie

```bash
graphify query "how are utility costs allocated between tenants"   # wycinek grafu dla pytania
graphify query "magic link login token rate limit" --budget 800    # krótsza odpowiedź
graphify explain "require_owner"                                   # symbol i jego sąsiedzi
graphify path "clone_tariff" "get_membership"                      # clone_tariff → require_owner → get_membership
graphify affected "allocate" --depth 2                             # co zależy od symbolu (przed jego zmianą)
graphify god-nodes --top 10                                        # najbardziej połączone węzły
```

- **Pytaj po angielsku, słowami z kodu.** Kod i docstringi są po angielsku, a dopasowanie idzie po
  słowach: polskie pytanie zwykle kończy się na `No matching nodes found`.
- `path` idzie zgodnie z kierunkiem wywołań. Brak ścieżki → `--undirected`. Ostrzeżenie
  `match was ambiguous` → podaj dokładniejszą nazwę.
- Obraz całości: `graphify-out/graph.html` (otwórz w przeglądarce) i `graphify-out/GRAPH_REPORT.md`.

## Graf w gicie

- **Commit z kodem:** hook wypisuje `[graphify] updating the code graph …`, robi pełną przebudowę
  (kilkadziesiąt sekund) i dodaje graf do commita. Commit samej dokumentacji (`*.md`, `docs/`,
  `.kiro/`, `.claude/`) pomija przebudowę.
- **Pominięcie:** `GRAPHIFY_SKIP_HOOK=1 git commit …` — graf zaktualizuje się przy następnym commicie z
  kodem. Błąd graphify nigdy nie blokuje commita, tylko ostrzega.
- **Graf powstaje z drzewa roboczego**, nie z indeksu: niezacommitowany kod też do niego trafi.
- **Nie uruchamiaj `graphify hook install`.** Instaluje przyrostowy hook `post-commit`, który daje inny
  graf niż pełna przebudowa (`graphify-ensure.cjs` i tak go usunie).
- **Po `git pull`** graf jest aktualny. Po merge'u z lokalnymi commitami jest sumą obu grafów i
  poprawi się przy następnym commicie z kodem.
- `graph.json` ma ok. 5 MB (ok. 250 KB po kompresji) i zmienia się w każdym commicie z kodem.

Ręczna przebudowa, zawsze z tym ziarnem (inaczej zmieni się podział na społeczności):

```bash
PYTHONHASHSEED=0 graphify update .
```

## Nazwy społeczności

```bash
PYTHONHASHSEED=0 graphify label . --backend=claude-cli   # ok. 1 min; subskrypcja Claude, nie płatne API
```

Przebudowa w hooku działa bez LLM. Gdy zmiana kodu przesunie podział, zmienione społeczności dostają
nazwę od swojego głównego węzła, a hook wypisuje `community set changed since labeling …`. Nawet mała
zmiana może tak przemianować kilkadziesiąt z ok. 300. Zapytania działają dalej, tylko nazwy są mniej
czytelne. Uruchom wtedy `label` co jakiś czas, np. po większym etapie, i dodaj `graphify-out/` do
commita.

## Framework pre-commit (opcjonalnie)

`.pre-commit-config.yaml` (ruff + gitleaks) to osobne narzędzie. Oba działają razem, ale **kolejność
ma znaczenie**: najpierw hook grafu, potem framework, który przeniesie go do `pre-commit.legacy` i
będzie dalej uruchamiał.

```bash
node .claude/hooks/graphify-ensure.cjs --plain
backend/.venv/Scripts/python.exe -m pre_commit install
```

Framework był pierwszy (komunikat „jest inny hook pre-commit”)? Uruchom
`backend/.venv/Scripts/python.exe -m pre_commit uninstall`, a potem obie komendy wyżej.

## Diagnostyka

```bash
grep -l flatflow-graphify-pre-commit .git/hooks/*   # hook na miejscu: pre-commit albo pre-commit.legacy
git ls-files graphify-out                           # dokładnie 3 pliki
node .claude/hooks/graphify-ensure.cjs --plain      # naprawa hooka i sterownika merge
```

- **Commit z kodem bez linii `[graphify] …`** → brak hooka, uruchom naprawę wyżej.
- **„jest inny hook pre-commit”** → najczęściej framework pre-commit zainstalowany przed hookiem grafu:
  kolejność naprawy w sekcji „Framework pre-commit”.
- **`Executable `/bin/sh` not found`** (Windows) → stara kopia hooka w `pre-commit.legacy`, uruchom naprawę wyżej.
- **`[graphify] not on PATH`** → `uv tool install graphifyy==0.9.50`, potem nowy terminal.
- **`Refusing to overwrite`** (po usunięciu dużej ilości kodu) → `PYTHONHASHSEED=0 graphify update . --force`.
- **Konflikt w `graphify-out/`** → `git checkout --ours graphify-out/`, przebudowa, `git add graphify-out/`.
  Nie usuwaj `graph.json`: bez niego przepadną nazwy społeczności.
- **Ostrzeżenie o `pyproject.toml` („zero nodes”)** jest nieszkodliwe: nie ma w nim symboli kodu.

## Wyłączanie

Usuń `.git/hooks/pre-commit` oraz wpis `SessionStart` w `.claude/settings.json` (inaczej hook wróci
przy następnej sesji Claude). Podpowiedzi wyłącza usunięcie wpisu `PreToolUse`.
