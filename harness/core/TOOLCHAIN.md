# Language Toolchain & Environment Standards

Load when initializing projects, configuring environments, adding dependencies, or writing run/test/scheduler commands.

- Use project-scoped package/env managers; never use global installs or ad-hoc `PYTHONPATH`/`PATH` hacks in scripts or schedulers (`launchd`/`cron`/`systemd`/CI).
- Respect existing committed lockfiles (`poetry.lock`, `package-lock.json`, `bun.lock`, `yarn.lock`) unless migration is requested.
- Expose CLIs via package metadata (`[project.scripts]`, `package.json` `bin`/`scripts`) and invoke via the manager runner.

| Language | Preferred Manager | Runner | Avoid (new projects) |
| :--- | :--- | :--- | :--- |
| Python | `uv` | `uv sync`, `uv run <cmd>` (`pyproject.toml` + `.python-version`) | `PYTHONPATH=src`, global `pip`, manual venv activation |
| TypeScript / JS | `pnpm` (or `bun`) | `pnpm install`, `pnpm run`, `pnpm exec` | Global `npm install -g` for project tools |
| Rust | `cargo` / `rustup` | `cargo run`, `cargo test` (`rust-toolchain.toml`) | Manual `rustc` |
| Go | `go` modules | `go run`, `go test` (`go.mod`) | Legacy `GOPATH` |
| Java / Kotlin | Gradle / Maven Wrapper | `./gradlew`, `./mvnw` | Unpinned global `gradle`/`mvn` |
| Ruby | `bundler` | `bundle exec <cmd>` | Global `gem install` without `Gemfile` |
