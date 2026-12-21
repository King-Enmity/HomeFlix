# HomeFlix contributor instructions

## Permanent branches

The repository must have only these four long-lived branches, using the exact case shown:

- `main`
- `Stable`
- `Coming-soon`
- `Development`

Never create another branch, including temporary, feature, hotfix, or automation branches. Never delete or rename a permanent branch without explicit maintainer instruction.

Write and test new code on `Development`. Use the existing permanent branches for promotions and pull requests; do not create a new branch for a task. Promotions from Development to Coming-soon to Stable to main require maintainer approval. Do not force push or rewrite branch history.

## Development principles

- Preserve existing work and inspect repository history and instructions before making changes.
- Keep the intended installation experience based on Docker Compose, persistent storage, and a unified setup wizard.
- Integrate existing media services through their documented APIs; keep the HomeFlix interface original and independent of any particular proprietary design.
- Do not commit real credentials, API tokens, local media files, or user configuration.
- Document configuration and limitations. Test changes before describing them as working.
- Treat HomeFlix as a media management platform for content users are authorized to access and store.
