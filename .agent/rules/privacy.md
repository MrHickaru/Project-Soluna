# Privacy & Git Hygiene Rule (Project Soluna)

- **NEVER** stage, commit, or push personal local data to Git:
  - `data/memory.db` (and `-wal`/`-shm`)
  - `data/identity.json`
  - `data/personality.json`
  - `data/shared/`
  - `data/generated/`
  - `.env`
  - `backups/`
- Only clean, blank templates (`.env.example`, `data/identity.example.json`, `data/personality.example.json`) may be tracked in Git.
- Always verify `git ls-files data/ .env* backups/` before pushing to `origin`.
