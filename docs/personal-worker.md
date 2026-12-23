# Personal worker for macOS

This is an opt-in contribution workflow for an operator who has authorized a specific GitHub identity to publish independently. Installing the public skill alone does not enable it. For a volunteer who chooses to use their own subscription, see [foreground sessions](reset-window.md).

## When it runs

- `status` reads the private journal. `window` reads Codex account limits through the app-server protocol without requesting a model turn.
- `auto` checks the configured account and weekly reset. It starts at most one attempt in the last 12 hours, provided each reported window has strictly more than 5% left. A missing weekly window, a stale reading, a second process or a changed reset prevents work. A single existing scheduler can invoke this check every 15 minutes. The project installs no scheduler on a volunteer's machine.
- `run` starts one manual session regardless of the weekly window. Both modes prioritize tracked open PRs and requests for changes on the recorded head. They wait if another review is pending. Otherwise they look for an invited bug or a maintainer-requested test. A URL supplied with `--issue` still goes through preflight. For inspection, `preview` makes no model calls and `draft` stops after local verification.
- `pause` prevents subsequent stages, including GitHub writes. `resume` removes this local stop flag. A previously sent request can still finish. A write with no receipt leaves a pending marker. Reconcile against the fork and PR on GitHub before clearing a marker. Never resend blindly.

## Installation boundary

Use a trusted copy of the scripts, Python 3.10+, GitHub CLI authenticated on github.com, Gitleaks, the macOS sandbox and a supported local runtime. Run from a trusted directory. Keep the provider outside checkouts. No provider credentials are bundled. The worker uses `~/.repo-neighbor/owner` (0700) and regular owner-only files (0600).

1. Supply a reviewed `provider.py` that reads a single text task on stdin and emits one JSON object. For a local request, `answer` holds the result and `usage` contains `source` set to `local`, a positive integer `tokens`, and both `paid` and `weekly` set to false. These fields record the provider decision. The adapter is responsible for enforcing funding **before** dispatch. An after-the-fact label cannot prevent charges.
2. For optional manual batches, first try local processing. Only unresolved public items may go to the adapter via `PUBLIC-BATCH` with at least two independent IDs. Require a fresh no-payment check and a daily or promotional reservation covering the maximum request. The adapter must stop on uncertain funding, use no billable tools or subscription fallback, and support `settle ID used|rejected` for any receipt it returns. Leave `public_batch` off unless that contract is implemented. Automatic runs use the local adapter only.
3. Create `ledger.json` containing `{"jobs":[]}`. Preserve an existing ledger to avoid duplicate work. Optionally supply `queue.md` with preferred public issue URLs. These are hints among current eligible results.
4. In `config.json`, set `login` to your GitHub login, `provider_sha256` to the exact digest of the trusted file, `account_digest` to SHA-256 of your local account ID in UTF-8 for the automatic window, and `publish` to false until explicit authorization. Keep all account material local. A mismatched identity or adapter digest must stop work.

```sh
python3 -E -s -B skills/repo-neighbor/scripts/neighbor.py status
python3 -E -s -B skills/repo-neighbor/scripts/neighbor.py window
python3 -E -s -B skills/repo-neighbor/scripts/neighbor.py preview
```

## How a candidate becomes a pull request

GitHub displays “with ChatGPT Codex Connector” next to a person's login. The finder checks `performed_via_github_app` against OpenAI's app ID, owner and slug. It samples up to 100 recently updated issues and PRs and up to 100 conversation comments when needed. A PR can establish participation directly. An issue or comment requires an owner, member, collaborator or contributor. A comment counts as participation. Only a merged PR can turn an app event into accepted-change evidence. Codex counts once even if several signals match.

To check a public badge outside the sample, run this command. It checks the event independently of stars, approval and availability.

```sh
python3 skills/repo-neighbor/scripts/quota.py check-activity 'https://github.com/orwa-mahmoud/nightshift/issues/219#issuecomment-7203456971'
```

Manual runs may pair two distinct unresolved issues when the local model declines both. Each task must still match its recorded base and issue state. Only a provider that confirms coverage may process the batch. The worker checks both patches separately and rejects incomplete batches. It publishes at most the current change. A second tested draft must pass fresh checks on a later manual run. If the provider cannot confirm funding, the worker stops without trying another provider.

Discovery samples 60 default-branch commits, 24 recently updated open or merged PRs and their last three commits, with up to ten authors per commit. If needed it tries up to 100 contributors. It recognizes known bot accounts and explicit author identities in GitHub's structured author data. A Git trailer can be self-declared. These signals establish public attribution, not the origin of every line or permission to use AI. Missing proof excludes the project. A truncated sample is marked partial.

The worker checks the [selection rules](roadmap.md), contribution policy, competing PRs, full issue discussion within the configured limit, open review capacity and volunteer reservations. Tasks with unresolved conditions or mandatory personal actions stop. The worker downloads a bounded snapshot, accepts only narrow source edits and a test, and runs fixed checks in isolated scratch directories. No dependency installation or project shell commands are allowed. Supported cases use Python unittest, Go testing or Node's built-in test runner for JS and TS. Unsupported runtimes, skipped checks, missing dependencies or incomplete evidence can leave a task unfinished.

For a bug, the new assertion must fail against the original code and pass after the change. A second model pass checks the diff. A fresh issue, branch and policy check precedes publication. Only a personal fork receives commits. The PR must reference the exact issue, include Repo Neighbor credit and pass readback against the expected owner, branch and commit. The worker never approves or merges an upstream PR. A change in the base during review requires reconciliation. Keep local module results separate from upstream CI.
