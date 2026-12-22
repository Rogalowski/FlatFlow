// SessionStart hook: keeps graphify self-maintaining in every clone.
//
// graphify-out/graph.json is tracked in git (with the community names), and the
// versioned pre-commit hook scripts/git-hooks/pre-commit rebuilds and stages it on
// every commit. .git/hooks is not versioned, so on session start this:
//   1. copies that pre-commit hook into .git/hooks (never over a foreign one);
//   2. removes graphify's own post-commit / post-checkout hooks — their incremental
//      rebuild gives a different graph than `graphify update .` and would leave
//      graph.json modified after every commit;
//   3. registers the graph.json union merge driver (.gitattributes: merge=graphify);
//   4. builds the graph in the background when graph.json is missing (it comes from
//      git, so only before the first commit that tracks it).
// It never blocks the session: any failure exits 0, and the build runs detached.

const fs = require('fs')
const os = require('os')
const path = require('path')
const { spawn, spawnSync } = require('child_process')

const projectDir = process.env.CLAUDE_PROJECT_DIR || process.cwd()
const gitDir = path.join(projectDir, '.git')
const hooksDir = path.join(gitDir, 'hooks')
const outDir = path.join(projectDir, 'graphify-out')
const logPath = path.join(os.homedir(), '.cache', 'graphify-rebuild.log')

const PRE_COMMIT_SRC = path.join(projectDir, 'scripts', 'git-hooks', 'pre-commit')
const PRE_COMMIT_MARKER = 'flatflow-graphify-pre-commit'
const GRAPHIFY_HOOK_BLOCKS = {
  'post-commit': ['# graphify-hook-start', '# graphify-hook-end'],
  'post-checkout': ['# graphify-checkout-hook-start', '# graphify-checkout-hook-end'],
}

function graphifyOnPath() {
  const exts = process.platform === 'win32'
    ? ['', ...(process.env.PATHEXT || '.EXE;.CMD;.BAT').split(';')]
    : ['']
  return (process.env.PATH || '')
    .split(path.delimiter)
    .filter(Boolean)
    .some((dir) => exts.some((ext) => fs.existsSync(path.join(dir, 'graphify' + ext.toLowerCase()))))
}

function readOrNull(file) {
  try {
    return fs.readFileSync(file, 'utf8')
  } catch {
    return null
  }
}

function installPreCommit() {
  // LF only: a CRLF copy (Git for Windows autocrlf) would break /bin/sh.
  const source = readOrNull(PRE_COMMIT_SRC)?.replaceAll('\r\n', '\n')
  if (source === undefined) return null
  let target = path.join(hooksDir, 'pre-commit')
  let current = readOrNull(target)
  if (current !== null && !current.includes(PRE_COMMIT_MARKER)) {
    // An own hook that calls ours is fine as it is.
    if (current.includes('scripts/git-hooks/pre-commit')) return null
    // The pre-commit framework (migration mode) keeps running ours as pre-commit.legacy.
    const legacy = path.join(hooksDir, 'pre-commit.legacy')
    if (!readOrNull(legacy)?.includes(PRE_COMMIT_MARKER)) {
      return 'w .git/hooks jest inny hook pre-commit — graf nie zaktualizuje się przy commicie (GRAPHIFY.md → Diagnostyka)'
    }
    target = legacy
    current = readOrNull(legacy)
  }
  if (current === source) return null
  fs.mkdirSync(hooksDir, { recursive: true })
  fs.writeFileSync(target, source)
  fs.chmodSync(target, 0o755)
  return current === null ? 'zainstalowano hook pre-commit (graf kodu w commicie)' : 'zaktualizowano hook pre-commit'
}

function removeGraphifyHooks() {
  const removed = []
  for (const [name, [start, end]] of Object.entries(GRAPHIFY_HOOK_BLOCKS)) {
    const file = path.join(hooksDir, name)
    const content = readOrNull(file)
    if (content === null) continue
    const from = content.indexOf(start)
    const to = content.indexOf(end)
    if (from === -1 || to === -1) continue
    const rest = content.slice(0, from) + content.slice(to + end.length)
    if (rest.replace(/^#!.*$/m, '').trim()) fs.writeFileSync(file, rest)
    else fs.unlinkSync(file)
    removed.push(name)
  }
  return removed.length ? `usunięto hooki graphify ${removed.join(', ')} (zastępuje je pre-commit)` : null
}

function registerMergeDriver() {
  const git = (args) => spawnSync('git', ['-C', projectDir, ...args], { encoding: 'utf8', windowsHide: true })
  const current = git(['config', '--get', 'merge.graphify.driver'])
  // No git on PATH (error) or a driver already set (also graphify's pinned one).
  if (current.error || (current.stdout || '').trim()) return null
  const ok = [
    ['merge.graphify.name', 'graphify graph.json union merge'],
    ['merge.graphify.driver', 'graphify merge-driver %O %A %B'],
  ].every(([key, value]) => git(['config', key, value]).status === 0)
  return ok ? 'zarejestrowano sterownik merge graph.json' : 'NIE udało się zarejestrować sterownika merge graph.json'
}

function buildGraphInBackground() {
  fs.mkdirSync(path.dirname(logPath), { recursive: true })
  const log = fs.openSync(logPath, 'a')
  fs.writeSync(log, `[graphify ensure] ${new Date().toISOString()} building graph in ${projectDir}\n`)
  const child = spawn('graphify', ['update', '.'], {
    cwd: projectDir,
    detached: true,
    windowsHide: true,
    stdio: ['ignore', log, log],
    // Same as the pre-commit hook: fixed seed (identical communities on every
    // machine), no dated backup copies (git history is the backup).
    env: { ...process.env, PYTHONHASHSEED: '0', GRAPHIFY_NO_BACKUP: '1' },
  })
  child.on('error', () => {})
  child.unref()
}

function main() {
  // Only a regular clone: in a worktree .git is a file.
  if (!fs.existsSync(gitDir) || !fs.statSync(gitDir).isDirectory()) return
  // Before the PATH check: graphify's old post-commit pins its interpreter and would
  // keep rewriting graph.json even when this session's PATH lacks graphify.
  const done = [installPreCommit(), removeGraphifyHooks()]
  if (!graphifyOnPath()) {
    done.push('graphify nie jest zainstalowany — graf kodu nie zaktualizuje się przy commicie. Uruchom: bash scripts/setup_dev.sh')
    emit(done.filter(Boolean).join('; '))
    return
  }

  done.push(registerMergeDriver())
  // Not on GRAPH_REPORT.md: with an unchanged graph `graphify update .` leaves the
  // outputs untouched and never writes the report, so it would rebuild every session.
  if (!fs.existsSync(path.join(outDir, 'graph.json'))) {
    buildGraphInBackground()
    done.push(`buduję graf kodu w tle (log: ${logPath})`)
  }
  const messages = done.filter(Boolean)
  if (messages.length) emit(`graphify: ${messages.join('; ')}.`)
}

function emit(message) {
  if (process.argv.includes('--plain')) process.stdout.write(message + '\n')
  else process.stdout.write(JSON.stringify({ systemMessage: message }))
}

try {
  main()
} catch {
  // Never break session start because of graphify.
}
