#!/usr/bin/env bash
# Shared runtime version probes (Node.js / python-build-standalone) used by
# scripts/setup_dev.sh and deploy.sh. Source this file and call:
#   probe_upstream_runtimes "$PY_BIN"
# Sets: NODE_CUR, NODE_LINE, NODE_LATEST, NODE_LTS_LINE,
#       PY_CUR, PY_LINE, PY_LATEST, PY_NEW_LINE.

probe_upstream_runtimes() {
  local py_bin="${1:-}"

  NODE_CUR="$(node -v 2>/dev/null | tr -d '\r' || true)"
  NODE_LINE="$(node -e 'process.stdout.write(process.versions.node.split(".")[0])' 2>/dev/null | tr -d '\r' || true)"
  NODE_LATEST=""
  NODE_LTS_LINE=""
  if [ -n "${NODE_LINE}" ]; then
    NODE_LATEST="$(curl -fsSL --max-time 5 "https://nodejs.org/dist/latest-v${NODE_LINE}.x/SHASUMS256.txt" 2>/dev/null \
      | sed -n "s/.*node-v\(${NODE_LINE}\.[0-9]*\.[0-9]*\)\.tar\.gz$/\1/p" | sort -V | tail -n1 || true)"
    # Newest LTS line: index.json is sorted newest first; "lts" is false or the codename.
    NODE_LTS_LINE="$(curl -fsSL --max-time 5 https://nodejs.org/dist/index.json 2>/dev/null | node -e '
let s = ""
process.stdin.on("data", (d) => (s += d)).on("end", () => {
  try {
    const row = JSON.parse(s).find((r) => r.lts)
    process.stdout.write(row ? row.version.slice(1).split(".")[0] : "")
  } catch {}
})' || true)"
  fi

  PY_CUR=""
  PY_LINE=""
  PY_LATEST=""
  PY_NEW_LINE=""
  if [ -n "${py_bin}" ] && [ -x "${py_bin}" ]; then
    PY_CUR="$("${py_bin}" -c 'import platform, sys; sys.stdout.write(platform.python_version())' 2>/dev/null | tr -d '\r' || true)"
    PY_LINE="${PY_CUR%.*}"
  fi
  local pbs_sums=""
  pbs_sums="$(curl -fsSL --max-time 5 "https://github.com/astral-sh/python-build-standalone/releases/latest/download/SHA256SUMS" 2>/dev/null || true)"
  if [ -n "${pbs_sums}" ]; then
    if [ -n "${PY_LINE}" ]; then
      PY_LATEST="$(sed -n "s/.*cpython-\(${PY_LINE//./\\.}\.[0-9]*\)+.*-x86_64-unknown-linux-gnu-install_only\.tar\.gz$/\1/p" <<<"${pbs_sums}" \
        | sort -V | tail -n1 || true)"
    fi
    PY_NEW_LINE="$(sed -n 's/.*cpython-\(3\.[0-9]*\)\.[0-9]*+.*-x86_64-unknown-linux-gnu-install_only\.tar\.gz$/\1/p' <<<"${pbs_sums}" \
      | sort -t. -k2,2n | tail -n1 || true)"
  fi
}

# Compare two dotted version strings ($2 > $3) using python ($1).
ver_gt() {
  local py_bin="$1" a="$2" b="$3"
  [ -n "${py_bin}" ] && [ -n "${a}" ] && [ -n "${b}" ] || return 1
  "${py_bin}" -c '
import re, sys
def parts(v):
    return [int(m.group()) for seg in v.lstrip("v").split(".") if (m := re.match(r"\d+", seg))]
sys.exit(0 if parts(sys.argv[1]) > parts(sys.argv[2]) else 1)
' "${a}" "${b}" 2>/dev/null
}

# Read @types/node and packageManager pnpm versions from frontend/package.json ($1).
# Sets: PKG_TYPES_NODE, PKG_TYPES_NODE_LINE, PKG_PNPM.
read_pkg_runtime_meta() {
  local pkg_json="$1" raw=""
  PKG_TYPES_NODE=""
  PKG_TYPES_NODE_LINE=""
  PKG_PNPM=""
  [ -f "${pkg_json}" ] || return 0
  raw="$(node -e '
const fs = require("node:fs");
const pkg = JSON.parse(fs.readFileSync(process.argv[1], "utf8"));
const tn = (pkg.devDependencies?.["@types/node"] || pkg.dependencies?.["@types/node"] || "").replace(/^[\^~]/, "");
const pm = (pkg.packageManager || "").match(/^pnpm@([0-9][0-9.]*)/)?.[1] || "";
process.stdout.write(`${tn}|${pm}|_`);
' "${pkg_json}" 2>/dev/null | tr -d '\r' || true)"
  IFS='|' read -r PKG_TYPES_NODE PKG_PNPM _ <<<"${raw}"
  PKG_TYPES_NODE_LINE="${PKG_TYPES_NODE%%.*}"
}
