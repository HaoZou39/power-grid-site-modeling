#!/usr/bin/env bash
set -e
cd -- "$(dirname -- "$0")"
if [[ "${CONDA_DEFAULT_ENV:-}" != torch311 ]]; then
  conda_bin="${CONDA_EXE:-conda}"
  if ! command -v "$conda_bin" >/dev/null; then
    echo '请先安装 Conda 并创建 torch311 环境，详见使用说明.md。' >&2
    exit 1
  fi
  source "$("$conda_bin" info --base)/etc/profile.d/conda.sh"
  conda activate torch311
fi
exec "${CONDA_PREFIX:?}/bin/python" -I -X utf8 launcher.py "$@"
