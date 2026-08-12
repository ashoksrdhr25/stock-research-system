#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
package_root="$(cd -- "${script_dir}/.." && pwd)"
export PYTHONDONTWRITEBYTECODE=1

python3 "${script_dir}/validate-package.py"
python3 -m unittest discover -s "${package_root}/scripts" -p 'test_*.py'
python3 -m unittest discover -s "${package_root}/skill/scripts" -p 'test_*.py'
python3 -m unittest discover -s "${package_root}/experimental/stock-research-system-v15/scripts" -p 'test_*.py'
python3 "${package_root}/companion-skills/build-company-context/scripts/validate_context_packet.py" --help >/dev/null

if ! command -v node >/dev/null 2>&1; then
  printf '%s\n' "Node.js is required for the 14-tab workbook builder." >&2
  exit 1
fi

node --check "${package_root}/skill/scripts/create_stock_research_workbook.mjs"
node --check "${package_root}/skill/scripts/create_business_drivers_workbook.mjs"
node --check "${package_root}/experimental/stock-research-system-v15/scripts/create_stock_research_workbook.mjs"
python3 "${package_root}/skill/scripts/assemble_research_packet.py" --help >/dev/null
python3 "${package_root}/skill/scripts/provider_readback.py" --help >/dev/null
python3 "${package_root}/skill/scripts/research_workflow.py" --help >/dev/null

# The public Site is part of the release surface. Package qualification must
# not stay green while its populated/empty-template validation or renderer is
# red.
(
  cd "${package_root}/site"
  npm test
  npm run lint
  npx tsc --noEmit
  npm run validate:reports
)

install_root="$(mktemp -d)"
cleanup() {
  rm -rf -- "${install_root}"
}
trap cleanup EXIT
if "${script_dir}/install-skill.sh" \
  --destination "${install_root}/default/stock-research-system"; then
  printf '%s\n' "Public-v2 release-candidate installer did not require explicit opt-in." >&2
  exit 1
fi
[[ ! -e "${install_root}/default" ]] || {
  printf '%s\n' "Refused default install created destination bytes." >&2
  exit 1
}

"${script_dir}/install-skill.sh" \
  --destination "${install_root}/candidate/stock-research-system" \
  --release-candidate
for installed_skill in stock-research-system build-company-context no-ai-slop; do
  [[ -f "${install_root}/candidate/${installed_skill}/SKILL.md" ]] || {
    printf 'Release-candidate install is missing %s\n' "${installed_skill}" >&2
    exit 1
  }
done
[[ -f "${install_root}/candidate/stock-research-system/scripts/research_workflow.py" ]]
[[ -f "${install_root}/candidate/stock-research-system/RELEASE_STATUS.json" ]]
cleanup
trap - EXIT

printf '%s\n' "Public-v2 release-candidate, companion, Site, and frozen experimental mechanics tests passed. Public v2 and V15 remain unqualified; stable v1.0.0 remains the declared default."
