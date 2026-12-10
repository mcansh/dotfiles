function pnpm-update-global -d "Update the standalone pnpm used by Nub outside pinned projects"
    if test (count $argv) -gt 1; or string match -q -- '-*' "$argv[1]"
        echo 'Usage: pnpm-update-global [version|tag]' >&2
        return 2
    end

    set -l target_version latest
    if test (count $argv) -eq 1
        set target_version "$argv[1]"
    end

    set -l pnpm_bin "$PNPM_HOME/bin/pnpm"
    command "$pnpm_bin" --dir /tmp self-update "$target_version"; or return $status
    command "$pnpm_bin" --dir /tmp --version
end
