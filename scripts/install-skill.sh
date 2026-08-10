#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
package_root="$(cd -- "${script_dir}/.." && pwd)"
source_dir="${package_root}/skill"
companion_root="${package_root}/companion-skills"
default_codex_root="${CODEX_HOME:-${HOME}/.codex}"
destination="${default_codex_root}/skills/stock-research-system"
replace=false

usage() {
  printf '%s\n' \
    "Usage: ./scripts/install-skill.sh [--destination PATH] [--replace]" \
    "" \
    "Installs the qualified stable package plus its two bundled companion skills." \
    "--destination names the stock-research-system directory; companions are" \
    "installed as siblings. The experimental V15 directory is never selectable."
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --destination)
      [[ $# -ge 2 ]] || { printf '%s\n' "--destination requires a path" >&2; exit 2; }
      destination="$2"
      shift 2
      ;;
    --replace)
      replace=true
      shift
      ;;
    --help|-h)
      usage
      exit 0
      ;;
    *)
      printf 'Unknown argument: %s\n' "$1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

python3 "${script_dir}/validate-package.py"

if [[ "$(basename -- "${destination}")" != "stock-research-system" ]]; then
  printf '%s\n' "--destination must end in /stock-research-system so companion destinations cannot collide." >&2
  exit 2
fi

destination_parent="$(dirname -- "${destination}")"
mkdir -p -- "${destination_parent}"

skill_names=("stock-research-system" "build-company-context" "no-ai-slop")
source_dirs=(
  "${source_dir}"
  "${companion_root}/build-company-context"
  "${companion_root}/no-ai-slop"
)
destinations=(
  "${destination}"
  "${destination_parent}/build-company-context"
  "${destination_parent}/no-ai-slop"
)

for index in "${!skill_names[@]}"; do
  if [[ ! -f "${source_dirs[$index]}/SKILL.md" ]]; then
    printf 'Bundled skill is missing: %s\n' "${source_dirs[$index]}/SKILL.md" >&2
    exit 1
  fi
done

existing=()
for target in "${destinations[@]}"; do
  [[ -e "${target}" ]] && existing+=("${target}")
done
if (( ${#existing[@]} > 0 )) && [[ "${replace}" != true ]]; then
  printf '%s\n' "One or more skill destinations already exist; refusing to overwrite:" >&2
  printf '  %s\n' "${existing[@]}" >&2
  printf '%s\n' "Re-run with --replace to move each existing skill to a timestamped backup first." >&2
  exit 1
fi

staging="$(mktemp -d "${destination_parent}/.stock-research-system.install.XXXXXX")"
cleanup() {
  if [[ -n "${staging:-}" && -d "${staging}" ]]; then
    rm -rf -- "${staging}"
  fi
}
trap cleanup EXIT

for index in "${!skill_names[@]}"; do
  mkdir -p -- "${staging}/${skill_names[$index]}"
  cp -R -- "${source_dirs[$index]}/." "${staging}/${skill_names[$index]}/"
done

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
if [[ "${replace}" == true ]]; then
  for target in "${destinations[@]}"; do
    if [[ -e "${target}" ]]; then
      backup="${target}.backup-${timestamp}"
      if [[ -e "${backup}" ]]; then
        printf 'Backup destination already exists: %s\n' "${backup}" >&2
        exit 1
      fi
      mv -- "${target}" "${backup}"
      printf 'Previous installation moved to %s\n' "${backup}"
    fi
  done
fi

for index in "${!skill_names[@]}"; do
  mv -- "${staging}/${skill_names[$index]}" "${destinations[$index]}"
done
rm -rf -- "${staging}"
staging=""
trap - EXIT

for index in "${!skill_names[@]}"; do
  if ! diff -qr -- "${source_dirs[$index]}" "${destinations[$index]}" >/dev/null; then
    printf 'Installed files do not match bundled skill %s at %s\n' \
      "${skill_names[$index]}" "${destinations[$index]}" >&2
    exit 1
  fi
done

printf 'Installed stable stock-research-system at %s\n' "${destination}"
printf 'Installed companion build-company-context at %s\n' "${destinations[1]}"
printf 'Installed companion no-ai-slop at %s\n' "${destinations[2]}"
printf '%s\n' "Google Sheets and Sites still require available authenticated connectors; missing delivery capabilities fail closed."
