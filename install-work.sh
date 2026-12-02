#!/usr/bin/env bash
# Work profile: full Ledidi dev environment on top of the shared core.
set -euo pipefail

DOTFILES="$HOME/.config"
# shellcheck source=install-common.sh
source "$DOTFILES/install-common.sh"

echo "── Installing WORK profile ───────────────────────"

run_core
brew_bundle "$DOTFILES/Brewfile.work"
setup_macos_defaults

# Work directories (also the marker that gates zsh/.zshrc.work).
# Worktrees live inside each repo at <repo>/.worktrees, not here.
echo "Creating work directory structure..."
mkdir -p \
  ~/work/.dev-stacks

# Work SSH config (github_work key + bitbucket), replacing the personal base
if [[ -d ~/.ssh ]]; then
  ln -sf "$DOTFILES/ssh/config.work" ~/.ssh/config
fi

# git/work/config signs ~/work commits with github_work; trust it locally so
# they verify. The key only exists on work machines, so it is appended to the
# generated ~/.ssh/allowed_signers instead of the tracked base.
add_allowed_signer philip.holm@ledidi.no ~/.ssh/github_work.pub

# Skills and agents: general sets plus the work-only ones. Skills are fanned
# into both roots (~/.claude/skills for Claude, ~/.agents/skills for Codex and
# Cursor). Work skills include Ledidi workflows, review-pr and
# address-feedback. Agents: none yet.
echo "Linking work skills and agents..."
link_entries ~/.claude/skills "$DOTFILES/skills" "$DOTFILES/skills.work"
link_entries ~/.agents/skills "$DOTFILES/skills" "$DOTFILES/skills.work"
link_entries ~/.claude/agents "$DOTFILES/claude/agents" "$DOTFILES/claude/agents.work"

# Global rules: the work version replaces the personal one run_core linked.
echo "Linking work global rules..."
ln -sfn "$DOTFILES/agents/AGENTS.work.md" ~/AGENTS.md
ln -sf "$DOTFILES/agents/AGENTS.work.md" ~/.claude/CLAUDE.md
ln -sfn "$DOTFILES/agents/AGENTS.work.md" ~/.codex/AGENTS.md

# Dev script symlinks in ~/bin
echo "Linking dev scripts..."
ln -sf "$DOTFILES/dev/dev.sh" ~/bin/dev
ln -sf "$DOTFILES/dev/tunnel.sh" ~/bin/tunnel
ln -sf "$DOTFILES/dev/setup-stack.sh" ~/bin/setup-stack
ln -sf "$DOTFILES/dev/wt-up.sh" ~/bin/wt-up
ln -sf "$DOTFILES/dev/wt-down.sh" ~/bin/wt-down
ln -sf "$DOTFILES/dev/sync-context.sh" ~/bin/sync-context
ln -sf "$DOTFILES/dev/sync-agent-configs.sh" ~/bin/sync-agent-configs

# Launch agents: the core set plus the work-only ones (JankyBorders).
setup_launch_agents "$DOTFILES/launchd" "$DOTFILES/launchd/work"

# Generate work agent configs (Datadog MCP + Codex work project-trusts)
bash "$DOTFILES/dev/dev.sh" agent-config apply --profile work

verify

cat <<'EOF'

Work setup complete. Manual follow-up:

  1. Set up Karabiner-Elements, AeroSpace, and Raycast
  2. Install Rex (it is not on Homebrew yet), then re-run this installer so
     it sets up the Rex agent skill and terminal type
  3. Restore ~/.ssh keys (github_work, bitbucket), then re-run so the work
     signing key is trusted for signature verification
  4. Create ~/.config/zsh/.zsh_secrets (incl. DD_API_KEY / DD_APP_KEY)
  5. Sign in to GitHub: gh auth login
  6. Install Docker Desktop only to run the patient services; dev stack runs without it
  7. Sign in to Cursor, Claude, Slack, AWS VPN, etc.
  8. Reload shell: exec zsh -l
EOF
