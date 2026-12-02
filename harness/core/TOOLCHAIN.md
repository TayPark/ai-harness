# Language Toolchain & Environment Standards

Load this reference when initializing a project, configuring a development environment, adding dependencies, or writing run/test/scheduler commands.

## Core Principles

1. **Prefer Project-Scoped Package & Environment Managers**: Always manage runtimes, virtual environments, and dependencies through the language's standard project manager rather than global installs or ad-hoc environment variables (`PYTHONPATH`, manual `PATH` hacks).
2. **Respect Existing Repo Lockfiles**: If a repository already commits a lockfile or toolchain config (e.g., `poetry.lock`, `package-lock.json`, `bun.lock`, `yarn.lock`), follow the existing tool unless the user asks to migrate.
3. **Zero Ad-Hoc Path Overrides**: Expose CLI entry points via package metadata (`[project.scripts]`, `package.json` `bin`/`scripts`) and execute them through the manager's runner (`uv run`, `pnpm exec`, `cargo run`, etc.).
4. **Automation & Schedulers**: In `launchd`, `cron`, `systemd`, or CI workflows, invoke the manager runner directly (e.g., `uv run <cli>`) instead of exporting `PYTHONPATH` or hardcoding system binaries.

## Default Toolchains by Language

| Language | Preferred Manager | Environment & Execution | Avoid (for new projects) |
| :--- | :--- | :--- | :--- |
| **Python** | `uv` | `uv init`, `uv sync`, `uv add`, `uv run <cmd>` with `pyproject.toml` + `.python-version` | `PYTHONPATH=src python3 ...`, global `pip install`, manual `source .venv/bin/activate` |
| **TypeScript / JS** | `pnpm` (or `bun` if chosen) | `pnpm install`, `pnpm add`, `pnpm run <script>`, `pnpm exec <bin>` | Global `npm install -g` for project-local tools |
| **Rust** | `cargo` / `rustup` | `cargo add`, `cargo run`, `cargo test` with `rust-toolchain.toml` | Manual `rustc` invocations |
| **Go** | `go` (modules) | `go mod init`, `go get`, `go run`, `go test` with `go.mod` | Legacy `GOPATH` workflows |
| **Java / Kotlin** | Gradle / Maven Wrapper | `./gradlew`, `./mvnw` | Relying on unpinned global `gradle`/`mvn` |
| **Ruby** | `bundler` | `bundle install`, `bundle exec <cmd>` | Global `gem install` without `Gemfile` |
