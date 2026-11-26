# Mac Setup

This repo is the source of truth for Philip's local Mac development environment.

An agent setting up a new Mac should use this file as the bootstrap checklist.

## Scope

This repo currently manages:

- Homebrew packages and VS Code/Cursor extensions via a core [Brewfile](/Users/philip/.config/Brewfile) plus per-profile [Brewfile.work](/Users/philip/.config/Brewfile.work) and [Brewfile.personal](/Users/philip/.config/Brewfile.personal)
- Shell config in [zsh/.zshrc](/Users/philip/.config/zsh/.zshrc) — git aliases, dev tool wrappers, Omarchy-style aliases (`n`, `g`, `d`, `t`), tmux layout functions (`tdl`, `tdlm`, `tsl`), and tool inits (eza, zoxide, fzf, starship, mise)
- Terminal config in [alacritty/alacritty.toml](/Users/philip/.config/alacritty/alacritty.toml) — JetBrainsMono Nerd Font, light/dark themes, Option-as-Alt for tmux
- Rex config in [rex/init.lua](/Users/philip/.config/rex/init.lua) — the tmux bindings moved to Rex, plus the ssh guard [rex/ssh_config](/Users/philip/.config/rex/ssh_config) that `rex terminfo setup` wrote
- Tmux config in [tmux/tmux.conf](/Users/philip/.config/tmux/tmux.conf) — Omarchy-style bindings (Ctrl+Space prefix, vim pane nav, Alt window/session nav, vi copy mode, vim-tmux-navigator, blue status bar)
- Neovim config in [nvim/](/Users/philip/.config/nvim/) — LazyVim with Tokyo Night theme and vim-tmux-navigator
- Cursor config in [cursor/settings.json](/Users/philip/.config/cursor/settings.json) and [cursor/keybindings.json](/Users/philip/.config/cursor/keybindings.json)
- Claude/Codex config under `claude/`, `codex/`, and `.claude/`. The base files hold only shared content; work-only bits (Datadog MCP, Codex `~/work` project-trusts) live in `*.work.*` overlays and are merged into the live files on work machines by [dev agent-config apply --profile work](/Users/philip/.config/dev/agent-config-apply.sh)
- Utility scripts under [dev](/Users/philip/.config/dev)
- Profile-based bootstrap: [install.sh](/Users/philip/.config/install.sh) `work|personal` dispatches to `install-work.sh` / `install-personal.sh`, both sourcing the shared `install-common.sh`

This repo does not fully manage:

- SSH keys
- GitHub authentication state
- 1Password/logins
- macOS system settings
- Docker Desktop installation
- Rex installation (not on Homebrew yet); once Rex is installed, the installer runs `rex skill setup` and `rex terminfo setup`
- Bun install state
- private secrets in `~/.config/zsh/.zsh_secrets`

## Before Wiping The Mac

Before erasing the machine, make sure the following are backed up or intentionally recoverable.

Critical:

- SSH keys in `~/.ssh`
- shell secrets in `~/.config/zsh/.zsh_secrets`
- any other local `.env` files or credentials not stored in this repo

Important:

- export or sync browser bookmarks, saved passwords, and profiles if they matter
- verify cloud credentials can be restored, including AWS config under `~/.aws` if needed
- confirm NVM-installed Node versions you rely on are documented somewhere
- confirm any manually installed global npm tools you care about are documented somewhere
- verify Karabiner/Aerospace or other app settings are either already in this repo or backed up elsewhere
- verify local databases, scratch files, Downloads, Desktop files, and note folders do not contain anything you still need

Useful final checks:

- run `gh auth status`
- inspect `~/.ssh`
- inspect `~/.config/zsh/.zsh_secrets`
- inspect `~/.aws`
- inspect `~/.cursor`, `~/.claude`, and `~/Library/Application Support` for app state you may want to preserve
- inspect `~/Documents`, `~/Desktop`, and `~/Downloads` for anything not synced elsewhere
- inspect `brew leaves` if you want to capture any additional intentionally installed tools into [Brewfile](/Users/philip/.config/Brewfile)

## Assumptions

- Machine is a fresh macOS install
- Repo will live at `~/.config`
- User account is `philip`
- Homebrew is installed to `/opt/homebrew`

If any of those change, adjust paths before linking files.

## Expected Folder Structure

This setup assumes a small number of stable top-level directories under `~`.

```text
~
├── .config
├── work
│   ├── <main repos>
│   └── .dev-stacks
├── private
├── vaults
└── bin
```

Notes:

- `~/.config` contains this repo and the managed local configuration
- `~/work` contains main working repositories such as `ledidi-monorepo`, `legacy`, and related work repos
- Git worktrees live inside each repo at `<repo>/.worktrees/<name>`, created with the harness-agnostic `dev worktree create` helper and torn down with `dev worktree destroy`
- `~/work/.dev-stacks` holds the `dev stack` state: each checkout's slot, pid files and logs, plus the shared PostgreSQL data and dependency cache in `.shared/`
- `~/private` contains private/personal repositories
- `~/vaults` contains Obsidian or other note vaults
- `~/bin` contains symlinks to helper scripts from this repo

## Bootstrap Order

1. Install Xcode Command Line Tools:

```sh
xcode-select --install
```

2. Install Homebrew:

```sh
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

3. Clone this repo to the expected location:

```sh
git clone <repo-url> ~/.config
```

4. Run the install script with a profile:

```sh
~/.config/install.sh personal   # personal machine, no work tooling
# or
~/.config/install.sh work       # full Ledidi dev environment
```

Both profiles share a common core via `install-common.sh`: Homebrew packages, directory creation, symlinks, stale symlink cleanup, neovim cache prep, and zsh-autosuggestions. The `work` profile additionally installs the Ledidi/dev tooling ([Brewfile.work](/Users/philip/.config/Brewfile.work)), links terminal compatibility aliases into `~/bin`, creates `~/work`, and runs `dev agent-config apply --profile work` to merge the Datadog MCP + Codex `~/work` project-trusts into the live agent configs; `personal` adds only [Brewfile.personal](/Users/philip/.config/Brewfile.personal). See [install.sh](/Users/philip/.config/install.sh) for details.

Note: tmux reads its config directly from `~/.config/tmux/tmux.conf` (XDG support since tmux 3.1). No `~/.tmux.conf` symlink is needed.

## Manual Follow-Up

These steps are intentionally not automated by this repo and should be handled manually:

- Create `~/.config/zsh/.zsh_secrets`
- Restore `~/.ssh`
- Sign in to GitHub CLI with `gh auth login`
- Work profile: sign in to Docker Desktop
- Reinstall or restore Cursor and sign in
- Reinstall or restore Claude Desktop / related apps if needed
- Create a sync code for Brave before wiping (Settings > Sync > Start a new Sync Chain)
- Install the latest LTS Node version and set it as the default:

```sh
nvm install --lts --latest-npm
nvm alias default 'lts/*'
```
- Restore Bun if still needed
- Increase key repeat speed for comfortable Vim navigation (System Settings > Keyboard):
  - Set **Key repeat rate** to **Fast**
  - Set **Delay until repeat** to **Short**
- Enable SSH while the screen is locked (lid open, on AC):
  - System Settings > General > Sharing > **Remote Login** = on
  - Prevent idle sleep on AC so sshd stays reachable (screen can still turn off):

    ```sh
    sudo pmset -c sleep 0 disksleep 0 tcpkeepalive 1
    ```

  - Verify with `pmset -g custom`. For lid-closed-on-AC over Wi-Fi you also need `sudo pmset -a disablesleep 1`, but that disables sleep on battery too — only set it if you want clamshell operation.
- Launch `nvim` once to bootstrap LazyVim plugins (takes ~30-60 seconds, requires internet)
- Start background apps:

```sh
open -a Karabiner-Elements
# Work profile only (JankyBorders is already running via the com.philip.borders launch agent):
open -a AeroSpace
open -a Raycast
```
- Install system-level LaunchDaemons from `launchd/daemons/`. These are not handled by `install.sh` (which only loads user-level LaunchAgents from `launchd/*.plist`, plus `launchd/work/*.plist` on the work profile). Currently:
  - `com.philip.helsenorge-test-v6-blackhole.plist` — routes the Helsenorge test endpoint's IPv6 address to `lo0` so traffic falls back to IPv4 and goes through the Ledidi AWS Client VPN (which only forwards IPv4). Only needed for engineers working on the Helsenorge/HelseID test integration; see the team's Confluence page for the full VPN setup (`.ovpn` profile, AWS VPN Client configuration).

    ```sh
    sudo install -m 644 -o root -g wheel \
      ~/.config/launchd/daemons/com.philip.helsenorge-test-v6-blackhole.plist \
      /Library/LaunchDaemons/
    sudo launchctl bootstrap system \
      /Library/LaunchDaemons/com.philip.helsenorge-test-v6-blackhole.plist
    ```

## Notes About Current Shell Config

[zsh/.zshrc](/Users/philip/.config/zsh/.zshrc) expects these tools or paths to exist:

- Homebrew in `/opt/homebrew`
- `~/bin`
- Docker Desktop CLI path
- `~/.nvm`
- `~/.pyenv`
- `~/.bun`
- `~/.config/zsh/.zsh_secrets`

If any of these are missing, the shell will still mostly work, but some PATH entries or commands may be ineffective until restored.

## Verification

Run these checks after setup:

```sh
# Core (both profiles)
brew bundle check --file ~/.config/Brewfile
zsh -lc 'command -v nvm uv brew tmux nvim gh'
zsh -lc 'command -v lazygit fzf bat eza zoxide starship rg fd'
cursor --list-extensions
tmux -V
nvim --version | head -n 1
nvm --version
uv --version

# Work profile only
brew bundle check --file ~/.config/Brewfile.work
zsh -lc 'command -v watchman lefthook'
zsh -lc 'dev --help'

# Personal profile only
brew bundle check --file ~/.config/Brewfile.personal
```

## Repo-Specific Tooling Installed Via Brewfile

The Brewfiles are split into a stable core baseline plus profile-specific sets.

The core [Brewfile](/Users/philip/.config/Brewfile) covers:

- CLI/runtime tools like `gh`, `tmux`, `neovim`, `nvm`, `uv`
- Modern CLI replacements: `bat`, `eza`, `fd`, `fzf`, `ripgrep`, `zoxide`, `starship`
- Development TUIs: `lazygit`, `btop`
- Runtime management: `mise`, `node`
- App casks like `alacritty` and `chai`
- Cursor/VS Code extensions needed for the current repo mix

[Brewfile.work](/Users/philip/.config/Brewfile.work) adds the Ledidi/dev tooling (`cloudflared`, `watchman`, `lefthook`, `opentofu`, `aws-vpn-client`, Chrome, `ngrok`, Slack) and the background apps the personal profile leaves out (Docker Desktop, `lazydocker`, AeroSpace, Raycast, JankyBorders, LinearMouse, Spotify); [Brewfile.personal](/Users/philip/.config/Brewfile.personal) adds Brave and Postgres 17.

If a new machine is missing something that should always be present, add it to the appropriate Brewfile — core, work, or personal — rather than documenting it only here.

## Left Out Of The Personal Profile To Save Memory

The personal Mac (MacBook Air, M2, 8 GB RAM) became unusably slow with these
running in the background. Most of them moved from the core `Brewfile` to
`Brewfile.work`, so the work profile still installs them and the personal
profile does not. The tmux AI watcher was deleted for both profiles.

| Tool | What it did | Where it lives now |
|---|---|---|
| Docker Desktop | Containers; its VM and two root helpers (`com.docker.vmnetd`, `com.docker.socket`) run all the time | `cask "docker-desktop"` in `Brewfile.work` |
| `lazydocker` | TUI for Docker | `brew "lazydocker"` in `Brewfile.work` |
| AeroSpace | Tiling window manager | `cask "nikitabobko/tap/aerospace"` in `Brewfile.work`; config in `aerospace/aerospace.toml` |
| Raycast | Launcher | `cask "raycast"` in `Brewfile.work` |
| LinearMouse | Reverses the scroll direction of the mouse but not the trackpad, sets the MX Master pointer speed, and makes back and forward work in every app. Replaces Logitech Options+, which installed two launch agents and a root updater daemon | `cask "linearmouse"` in `Brewfile.work`; config in `linearmouse/linearmouse.json` |
| Spotify | Music player; keeps a cache of about 1 GB | `cask "spotify"` in `Brewfile.work` |
| Tailscale | VPN client; installs a network extension and a root-owned `tailscale` command | Deleted from `Brewfile.personal`. Add `cask "tailscale-app"` back to it |
| JankyBorders | Coloured border around the active window | `brew "felixkratz/formulae/borders"` in `Brewfile.work`; launch agent in `launchd/work/com.philip.borders.plist`; config in `borders/bordersrc` |
| tmux AI watcher | Polled tmux every 2 seconds and showed a yellow `!` on windows where Codex or Claude waited for input | Deleted. Restore `tmux/ai-attention-watch.sh` and the `@ai_attention` lines in `tmux/tmux.conf` from git history: `git log --diff-filter=D -- tmux/ai-attention-watch.sh` |

Postgres 17 stays in `Brewfile.personal` but is not started at login. Start it
when you need it with `brew services start postgresql@17`.

To add the apps back on a Mac with more RAM, move their lines from
`Brewfile.work` to the core `Brewfile` (for both profiles) or to
`Brewfile.personal`, together with the `tap` lines they need. For borders,
move the plist back from `launchd/work/` to `launchd/`. Then run
`./install.sh personal`.

## Agent Rules

When using this repo to provision a new Mac:

- Prefer updating the appropriate Brewfile (core/work/personal) over ad hoc installs
- Prefer symlinks into `~/.config` rather than copying files
- Do not overwrite secrets, SSH keys, or auth state
- Keep the repo path at `~/.config` unless there is a strong reason not to
- If a tool is required by [zsh/.zshrc](/Users/philip/.config/zsh/.zshrc), either install it or clearly document the missing dependency
