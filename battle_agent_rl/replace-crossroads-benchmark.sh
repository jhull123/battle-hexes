#!/usr/bin/env bash
# Train and verify a Crossroads campaign, then explicitly replace its bundle.
set -euo pipefail

usage() {
    cat <<'EOF'
Usage:
  replace-crossroads-benchmark.sh run WORK_DIR [HELD_OUT_SEED_START]
  replace-crossroads-benchmark.sh replace WORK_DIR
  replace-crossroads-benchmark.sh inspect [WORK_DIR] [--report]

run      Create a fresh workspace and Python 3.12 venv. Train, validate,
         evaluate 64 held-out seeds (default start: 190000), and replay the
         audit using the host architecture's pinned PPO dependencies.
replace  Install the verified run as the canonical 09-crossroads bundle
         and keep the previous bundle in WORK_DIR/previous-bundle.
inspect  Show progress, saved results, and integrity checks without running
         games. Omit WORK_DIR to inspect the canonical bundle. Use --report
         to include the full held-out table.
EOF
}

die() {
    printf 'Error: %s\n' "$*" >&2
    exit 1
}

timed() {
    local label=$1 start=$SECONDS status=0
    shift
    printf '\n==> %s\n' "$label"
    "$@" || status=$?
    if (( status != 0 )); then
        printf '<== %s failed after %ss (exit %s)\n' \
            "$label" "$((SECONDS - start))" "$status" >&2
        return "$status"
    fi
    printf '<== %s finished in %ss\n' "$label" "$((SECONDS - start))"
}

prepare_config() {
    jq --argjson start "$1" \
        '.held_out_seeds = "\($start):\($start + 64)"' \
        "$bundle/campaign.json" > "$config"
}

campaign() {
    "$python" -m battle_agent_rl.experiments.ppo.cli "$@" \
        --config "$config" --run-dir "$run_dir"
}

replay_audit() {
    campaign held-out --replay-audit |
        tee "$run_dir/held-out/replay-verification.txt"
}

record_verification() (
    cd "$work_dir" || exit
    if ! jq -e '.valid == true and ([.matchups[].completed] | add) == 768
        and all(.matchups[]; .cutoff_count == 0)' \
        run/held-out/report.json >/dev/null; then
        die "Expected a valid held-out report with 768 completions and no cutoffs."
    fi
    if ! sha256sum campaign.json run/*.json run/candidates/*/manifest.json \
        run/selected/* run/validation/* run/held-out/* > verified.sha256.tmp; then
        die "Could not record the verified run's checksums."
    fi
    mv verified.sha256.tmp verified.sha256
)

run_benchmark() {
    local first_seed=$1 requirements start=$SECONDS
    case "$(uname -m)" in
        x86_64) requirements=requirements-ppo-x86-serving.txt ;;
        aarch64|arm64) requirements=requirements-ppo-serving.txt ;;
        *) die "No pinned PPO runtime for architecture $(uname -m)." ;;
    esac
    command -v python3.12 >/dev/null || die "Python 3.12 is required."
    command -v jq >/dev/null || die "jq is required."
    mkdir -- "$work_dir" || die "Use a fresh workspace with an existing parent."
    printf 'Campaign workspace: %s\n' "$work_dir"

    export PYTHONPATH="$repo_root/battle_agent_rl/src:$repo_root/battle_hexes_core/src"
    export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1

    timed "Prepare the campaign configuration" prepare_config "$first_seed"
    timed "Create the Python 3.12 virtual environment" python3.12 -m venv "$work_dir/venv"
    timed "Install dependencies from $requirements" \
        "$python" -m pip install -r requirements.txt -r "$requirements"
    timed "Train Crossroads checkpoint candidates" campaign train
    timed "Validate candidates and freeze the selection" campaign validate
    timed "Evaluate the frozen checkpoint on held-out seeds" campaign held-out
    timed "Replay the held-out audit" replay_audit
    timed "Check the report and record verified checksums" record_verification

    cat "$run_dir/held-out/report.txt"
    printf '\nBenchmark verified in %ss. To install it:\n  %q replace %q\n' \
        "$((SECONDS - start))" "$script_path" "$work_dir"
}

recover_bundle() {
    if [[ -d "$staging/previous" && ! -e "$bundle" ]]; then
        mv -T -- "$staging/previous" "$bundle" ||
            printf 'Previous bundle is still at %s/previous\n' "$staging" >&2
    fi
    if [[ -d "$staging" ]]; then
        printf 'Replacement files remain at %s\n' "$staging" >&2
    fi
}

replace_bundle() {
    [[ -f "$work_dir/verified.sha256" ]] ||
        die "No verified benchmark in $work_dir. Run the benchmark first."
    (cd "$work_dir" && sha256sum --check --quiet verified.sha256) ||
        die "The run changed after verification. The canonical bundle was not touched."

    # Serialize replacements and stage on the canonical bundle's filesystem.
    exec 9< "${bundle%/*}"
    flock -n 9 || die "Another replacement is in progress."
    [[ ! -e "$backup" && ! -L "$backup" ]] ||
        die "A previous bundle already exists in $work_dir."
    [[ -d "$bundle" && ! -L "$bundle" ]] ||
        die "Canonical bundle is missing or is a symlink: $bundle"
    staging=$(mktemp -d "${bundle%/*}/.09-crossroads.XXXXXX")
    trap recover_bundle EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM

    mkdir "$staging/new"
    rsync -a --exclude='/candidates/*/checkpoint.zip' "$run_dir/" "$staging/new/"
    cp -- "$config" "$staging/new/campaign.json"
    cp -- "$bundle/campaign-super.json" "$staging/new/campaign-super.json"
    gzip -n -- "$staging/new/scenario.json" "$staging/new/training.json" \
        "$staging/new"/validation/games-*.json \
        "$staging/new/held-out/audit.json" "$staging/new/held-out/games.json"

    mv -T -- "$bundle" "$staging/previous"
    mv -T -- "$staging/new" "$bundle"
    mv -T -- "$staging/previous" "$backup"
    rmdir -- "$staging"
    trap - EXIT INT TERM
    printf 'Replaced %s with the verified checkpoint, campaign reports and replay evidence.\n' \
        "${bundle#"$repo_root"/}"
    printf 'Previous bundle saved at %s. Review the replacement with git status.\n' "$backup"
}

script_path=$(realpath -- "${BASH_SOURCE[0]}")
repo_root=$(dirname -- "$(dirname -- "$script_path")")
bundle="$repo_root/battle_agent_rl/campaigns/ppo/09-crossroads"

case "${1:-}" in
    -h|--help) usage; exit 0 ;;
    inspect)
        shift
        PYTHONPATH="$repo_root/battle_agent_rl/src" exec python3.12 -B \
            -m battle_agent_rl.experiments.ppo.inspect_benchmark \
            --bundle "$bundle" "$@"
        ;;
    run)
        (( $# == 2 || $# == 3 )) || die "Usage: run WORK_DIR [HELD_OUT_SEED_START]"
        first_seed=${3:-190000}
        [[ "$first_seed" =~ ^(0|[1-9][0-9]*)$ ]] ||
            die "Held-out seed start must be a nonnegative integer."
        ;;
    replace)
        (( $# == 2 )) || die "Usage: replace WORK_DIR"
        ;;
    *) usage >&2; exit 2 ;;
esac

work_dir=$(realpath -m -- "$2")
case "$work_dir/" in
    "$bundle/"*|"$repo_root/battle_agent_rl/archive/ppo/"*)
        die "Choose a workspace outside the canonical and serving bundles."
        ;;
esac
config="$work_dir/campaign.json"
run_dir="$work_dir/run"
python="$work_dir/venv/bin/python"
backup="$work_dir/previous-bundle"

cd "$repo_root"
case "$1" in
    run) run_benchmark "$first_seed" ;;
    replace) replace_bundle ;;
esac
