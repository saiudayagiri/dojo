"""The few lines of shell that call `dojo check` after each command."""

ZSH = r'''
# dojo: git tips after each command. Remove this block to uninstall.
_dojo_preexec() { _dojo_cmd="$1"; }
_dojo_precmd() {
  local code=$?
  [[ -n "$_dojo_cmd" ]] || return $code
  command dojo check --exit "$code" --cmd "$_dojo_cmd" 2>/dev/null
  _dojo_cmd=""
  return $code
}
autoload -Uz add-zsh-hook
add-zsh-hook preexec _dojo_preexec
add-zsh-hook precmd _dojo_precmd
'''

BASH = r'''
# dojo: git tips after each command. Remove this block to uninstall.
_dojo_prompt() {
  local code=$?
  local entry
  entry=$(HISTTIMEFORMAT='' builtin history 1 2>/dev/null)
  if [ -n "$entry" ] && [ "$entry" != "$_dojo_entry" ]; then
    if [ -n "${_dojo_entry+set}" ]; then
      command dojo check --exit "$code" --cmd "$(printf '%s' "$entry" | sed 's/^ *[0-9]* *//')" 2>/dev/null
    fi
    _dojo_entry=$entry
  fi
  return $code
}
case "$(declare -p PROMPT_COMMAND 2>/dev/null)" in
  "declare -a"*) PROMPT_COMMAND=(_dojo_prompt "${PROMPT_COMMAND[@]}") ;;
  *) PROMPT_COMMAND="_dojo_prompt${PROMPT_COMMAND:+;$PROMPT_COMMAND}" ;;
esac
'''

SNIPPETS = {"zsh": ZSH, "bash": BASH}
