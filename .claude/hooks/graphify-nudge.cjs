// PreToolUse hook: nudges Claude to query the graphify knowledge graph before
// searching or reading raw source files.
//
// Written in Node (not bash) so the same hook command runs unchanged whether
// Claude Code executes hooks through Git Bash (macOS/Linux, Windows with Git
// in the standard location) or PowerShell (Windows without detected Git Bash).
// It never blocks a tool call: any failure just exits 0 without output.

const fs = require('fs')
const path = require('path')

const projectDir = process.env.CLAUDE_PROJECT_DIR || process.cwd()
// Default output dir of the graphify CLI; tracked in git, updated by the pre-commit hook.
const graphPath = path.join(projectDir, 'graphify-out', 'graph.json')

const SEARCH_COMMAND = /(^|[\s|;&(])(grep|rg|ripgrep|find|fd|ack|ag|findstr|Select-String)(\s|$)|Get-ChildItem\b.*-Recurse/i

// Code only: the graph is built from code (.graphifyignore drops *.md and docs/), so
// nudging before reading documentation would send Claude to a graph without it.
const SOURCE_EXTS = [
  '.py', '.js', '.mjs', '.cjs', '.ts', '.tsx', '.jsx', '.vue', '.go', '.rs', '.java', '.rb',
  '.c', '.h', '.cpp', '.hpp', '.cc', '.cs', '.kt', '.swift', '.php', '.scala', '.lua', '.sh',
]

const SEARCH_CONTEXT =
  'MANDATORY: graphify-out/graph.json exists. You MUST run `graphify query "<question>"` ' +
  'before grepping raw files. Only grep after graphify has oriented you, or to modify/debug specific lines.'

const READ_CONTEXT =
  'MANDATORY: graphify-out/graph.json exists. You MUST run graphify before reading source files. ' +
  'Use: `graphify query "<question>"` (scoped subgraph), ' +
  '`graphify explain "<concept>"`, or `graphify path "<A>" "<B>"`. Only read raw files after graphify has oriented you, ' +
  'or to modify/debug specific lines. This rule applies to subagents too — include it in ' +
  'every subagent prompt involving code exploration.'

function contextFor(event) {
  const tool = String(event.tool_name || '')
  const input = event.tool_input || {}

  if (tool === 'Bash' || tool === 'PowerShell') {
    return SEARCH_COMMAND.test(String(input.command || '')) ? SEARCH_CONTEXT : null
  }

  if (tool === 'Grep') return SEARCH_CONTEXT

  if (tool === 'Read' || tool === 'Glob') {
    const target = [input.file_path, input.pattern, input.path]
      .filter(Boolean)
      .join(' ')
      .toLowerCase()
      .replace(/\\/g, '/')
    if (target.includes('graphify-out/')) return null
    return SOURCE_EXTS.some((ext) => target.includes(ext)) ? READ_CONTEXT : null
  }

  return null
}

// Only nudge where graphify can actually run; on a machine without it the
// reminder would just send Claude after a command that doesn't exist.
function graphifyOnPath() {
  const exts = process.platform === 'win32'
    ? ['', ...(process.env.PATHEXT || '.EXE;.CMD;.BAT').split(';')]
    : ['']
  return (process.env.PATH || '')
    .split(path.delimiter)
    .filter(Boolean)
    .some((dir) => exts.some((ext) => fs.existsSync(path.join(dir, 'graphify' + ext.toLowerCase()))))
}

function main(raw) {
  const event = JSON.parse(raw || '{}')
  const context = contextFor(event)
  if (!context || !fs.existsSync(graphPath) || !graphifyOnPath()) return
  process.stdout.write(
    JSON.stringify({
      hookSpecificOutput: { hookEventName: 'PreToolUse', additionalContext: context },
    }),
  )
}

let raw = ''
process.stdin.setEncoding('utf8')
process.stdin.on('data', (chunk) => {
  raw += chunk
})
process.stdin.on('end', () => {
  try {
    main(raw)
  } catch {
    // Never break the tool call because of the nudge.
  }
  process.exit(0)
})
