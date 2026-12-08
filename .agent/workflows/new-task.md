1. Read the GitHub issue named (use `gh issue view <n>`).
2. `git switch main && git pull && git switch -c feat/<phase>-<slug>`.
3. Produce an implementation plan artifact; wait for approval if > 3 files change.
4. Implement with tests. Run `make lint test`.
5. For UI: run the extension build / dev server in the browser and attach screenshots.
6. Commit with Conventional Commits, push, `gh pr create` using the PR template, `Closes #<n>`.
