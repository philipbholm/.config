#!/usr/bin/env bash
# Personal profile: core environment with no work tooling.
set -euo pipefail

DOTFILES="$HOME/.config"
# shellcheck source=install-common.sh
source "$DOTFILES/install-common.sh"

echo "── Installing PERSONAL profile ───────────────────"

run_core
brew_bundle "$DOTFILES/Brewfile.personal"
setup_macos_defaults

verify

cat <<'EOF'

Personal setup complete. Manual follow-up:

  1. Set up Karabiner-Elements, Brave, and Chai
  2. Install Rex (it is not on Homebrew yet), then re-run this installer so
     it sets up the Rex agent skill and terminal type
  3. Restore ~/.ssh keys (github)
  4. Create ~/.config/zsh/.zsh_secrets
  5. Sign in to GitHub: gh auth login
  6. Reload shell: exec zsh -l
EOF
