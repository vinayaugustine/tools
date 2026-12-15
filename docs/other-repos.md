# Sending tool work here from another repo

Put this in the other repo's `AGENTS.md` (or `CLAUDE.md`), so that a request
such as "build a tool in the tools repo for storygraph export" made while working
there ends up in this repo:

```markdown
## Tools

Standalone tools (scripts, converters, one-off utilities that are not part of
this project's own build) live in the tools repo, not here: `~/dev/tools`
locally, or https://github.com/vinayaugustine/tools from a cloud session. When asked to "build a tool in the tools repo", or when a task needs a tool
like that, make it there and follow `~/dev/tools/AGENTS.md`. In this repo,
change only what uses the tool, and link the tool's folder from the issue or PR.
```

To make it apply everywhere instead, the same paragraph can go in
`~/.claude/CLAUDE.md`.

What the agent does then is in [../AGENTS.md](../AGENTS.md#work-that-starts-in-another-repo).
