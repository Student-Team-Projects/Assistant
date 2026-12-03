# Bash Assistant - zsh integration. Add to ~/.zshrc:
#   source /path/to/repo/shell/asst.zsh
#
# A line starting with '#' is a shell comment, so Enter runs nothing.
# zshaddhistory remembers such a line, and precmd runs asst for it
# as a normal foreground program right before the next prompt.
#
# Settings: ASST_PYTHON (default: repo .venv or python3), ASST_HISTORY (default: 10).

[[ -o interactive ]] || return 0
(( ${+__asst_loaded} )) && return 0
typeset -g __asst_loaded=1

typeset -g ASST_ROOT=${${(%):-%x}:A:h:h}    # repo root
if [[ -z $ASST_PYTHON ]]; then
    if [[ -x $ASST_ROOT/.venv/bin/python ]]; then
        typeset -g ASST_PYTHON=$ASST_ROOT/.venv/bin/python
    else
        typeset -g ASST_PYTHON=python3
    fi
fi
: ${ASST_HISTORY:=10}

setopt interactive_comments    # otherwise zsh runs '# ...' as a command

typeset -g __asst_pending=     # question waiting for precmd

# Called for every entered line, before it runs.
__asst_addhistory() {
    local line=${1%$'\n'}
    [[ $line =~ '^[[:space:]]*#' ]] && __asst_pending=$line
    return 0    # keep the line in history
}

# Called before each prompt. Must run first so $? is still the last command's status.
__asst_precmd() {
    local last_exit=$?
    [[ -n $__asst_pending ]] || return 0
    local line=$__asst_pending
    __asst_pending=
    local prefill=${XDG_RUNTIME_DIR:-${TMPDIR:-/tmp}}/asst-$$.prefill

    # -P: don't put the current directory on sys.path, so a local 'asst' dir can't shadow us
    PYTHONPATH=$ASST_ROOT${PYTHONPATH:+:$PYTHONPATH} "$ASST_PYTHON" -P -m asst \
        --session $$ \
        --cwd $PWD \
        --exit $last_exit \
        --shell zsh \
        --prefill-file $prefill \
        --history "$(fc -ln -$ASST_HISTORY 2>/dev/null)" \
        -- "$line"

    # asst may leave a command for the next prompt (e.g. `cd` to where the agent ended up)
    if [[ -s $prefill ]]; then
        print -z -- "$(<$prefill)"
    fi
    rm -f -- $prefill
}

autoload -Uz add-zsh-hook
add-zsh-hook zshaddhistory __asst_addhistory
precmd_functions=(__asst_precmd ${precmd_functions:#__asst_precmd})
