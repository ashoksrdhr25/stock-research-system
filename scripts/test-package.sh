#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
package_root="$(cd -- "${script_dir}/.." && pwd)"
export PYTHONDONTWRITEBYTECODE=1

python3 "${script_dir}/validate-package.py"
python3 -m unittest discover -s "${package_root}/skill/scripts" -p 'test_*.py'
python3 -m unittest discover -s "${package_root}/experimental/stock-research-system-v15/scripts" -p 'test_*.py'
python3 "${package_root}/companion-skills/build-company-context/scripts/validate_context_packet.py" --help >/dev/null

if ! command -v node >/dev/null 2>&1; then
  printf '%s\n' "Node.js is required for the 14-tab workbook builder." >&2
  exit 1
fi

node --check "${package_root}/skill/scripts/create_stock_research_workbook.mjs"
node --check "${package_root}/experimental/stock-research-system-v15/scripts/create_stock_research_workbook.mjs"

install_root="$(mktemp -d)"
cleanup() {
  rm -rf -- "${install_root}"
}
trap cleanup EXIT
"${script_dir}/install-skill.sh" \
  --destination "${install_root}/skills/stock-research-system"
for installed_skill in stock-research-system build-company-context no-ai-slop; do
  [[ -f "${install_root}/skills/${installed_skill}/SKILL.md" ]] || {
    printf 'Clean-room install is missing %s\n' "${installed_skill}" >&2
    exit 1
  }
done
cleanup
trap - EXIT

printf '%s\n' "Stable, companion, and experimental mechanics tests passed. Experimental V15 remains unqualified and non-installable."
