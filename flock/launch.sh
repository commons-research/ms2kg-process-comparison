#!/usr/bin/env bash
set -euo pipefail

job="${MS2KG_WORK:?}/flock"
checkouts=$(realpath -e -- "${FLOCK_ROOT:-${MS2KG_ROOT:?}/flock/upstream}")
# Mato resolves a relative target directory against its invocation directory.
if [[ -n ${CARGO_TARGET_DIR:-} ]]; then
    CARGO_TARGET_DIR=$(realpath -m -- "$CARGO_TARGET_DIR")
    export CARGO_TARGET_DIR
fi
mato="${CARGO_TARGET_DIR:-$checkouts/mato/target}/release/mato"
matcher="${CARGO_TARGET_DIR:-$checkouts/spectral-matcher/target}/release/spectral-matcher"
enpkg=${ENPKG_ROOT:-${MS2KG_ROOT:?}/legacy_enpkg/upstream-fixed}
sirius=${PATH_TO_SIRIUS:-$enpkg/sirius-install/sirius/bin/sirius}

case ${1:-} in
    prepare)
        while read -r species revision upstream; do
            source_directory="$checkouts/$species"
            if [[ $(git -C "$source_directory" rev-parse HEAD) != "$revision" ]]; then
                echo "Expected $species at $revision in $source_directory" >&2
                exit 1
            fi
            if [[ -n $(git -C "$source_directory" diff --name-only --no-renames HEAD --) ]]; then
                echo "Unexpected tracked source changes in $source_directory" >&2
                exit 1
            fi
        done < "${MS2KG_ROOT:?}/flock/sources.lock"
        [[ -x $sirius ]] || { echo "Missing SIRIUS executable $sirius; set PATH_TO_SIRIUS" >&2; exit 1; }
        references=$(realpath -m -- "${FLOCK_REFERENCES:-$MS2KG_ROOT/build/flock-references}")
        mkdir -p -- "$references"
        if [[ ! -f $references/isdb_lotus_pos_energySum.mgf ]]; then
            curl -fL --retry 3 -o "$references/isdb_lotus_pos_energySum.mgf.part" 'https://zenodo.org/records/14887271/files/isdb_lotus_pos_energySum.mgf?download=1'
            mv -- "$references/isdb_lotus_pos_energySum.mgf.part" "$references/isdb_lotus_pos_energySum.mgf"
        fi
        if [[ ! -f $references/230106_frozen_metadata.csv ]]; then
            curl -fL --retry 3 'https://zenodo.org/records/7534071/files/230106_frozen_metadata.csv.gz?download=1' | gzip -dc > "$references/230106_frozen_metadata.csv.part"
            mv -- "$references/230106_frozen_metadata.csv.part" "$references/230106_frozen_metadata.csv"
        fi
        mkdir -- "$job"
        cd -- "$job"
        cp -- "${MS2KG_ROOT:?}/flock/job.toml" .
        ln -s -- "${MS2KG_INPUT:?}" canonical-input
        ln -s -- "$checkouts" checkouts
        ln -s -- "$references" references
        mkdir -- wikidata
        cp -- "$MS2KG_ROOT/flock/"{references.sha256,sources.lock} .
        sha256sum --check --strict references.sha256
        cd -- "$checkouts"
        for species in mato machaca peregrino cunaguaro picoto hocofaisan spectral-matcher; do
            "${CARGO:-cargo}" build --locked --release --manifest-path "$species/Cargo.toml" --bin "$species" --target-dir "${CARGO_TARGET_DIR:-$checkouts/$species/target}"
        done
        # Every trial rebuilds both Wikidata indexes from QLever, outside the timer, and records how long that took and what it fetched.
        cunaguaro="${CARGO_TARGET_DIR:-$checkouts/cunaguaro/target}/release/cunaguaro"
        seconds=$(mktemp)
        for index in taxon:taxa chemical:chemicals; do
            kind=${index%%:*}
            file="$job/wikidata/${index#*:}.sqlite"
            output=$(/usr/bin/time -f %e -o "$seconds" "$cunaguaro" "$kind-index" --index "$file" 2>&1)
            printf '%s\n' "$output"
            fetched=$(grep -o 'fetched_at=[^ ]*' <<< "$output" | cut -d= -f2)
            printf '%s\t%s\t%s\t%s\n' "$kind" "$(< "$seconds")" "$(sha256sum -- "$file" | cut -d' ' -f1)" "$fetched" >> "$MS2KG_WORK/index-build.tsv"
        done
        rm -- "$seconds"
        "$mato" inspect --config "$job/job.toml"
        ;;
    run)
        "$mato" run --config "$job/job.toml"
        if [[ -f $enpkg/.env ]]; then
            set -a
            source "$enpkg/.env"
            set +a
        fi
        : "${SIRIUS_USERNAME:?Missing SIRIUS_USERNAME}" "${SIRIUS_PASSWORD:?Missing SIRIUS_PASSWORD}"
        exec python3 -I -B "$MS2KG_ROOT/flock/sirius.py" "$job" --sirius "$sirius" --matcher "$matcher"
        ;;
    *)
        echo 'Usage: bash flock/launch.sh prepare|run' >&2
        exit 2
        ;;
esac
