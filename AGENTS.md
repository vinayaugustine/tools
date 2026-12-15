# Agent instructions for the tools repo

This repo holds small, self-contained tools: scripts, command-line programs and
single-page web tools. Each tool lives in its own folder at the top level. The
model is [simonw/tools](https://github.com/simonw/tools): many small things, each
easy to read, run and throw away.

## Layout

```
README.md            index of every tool, one line each
AGENTS.md            this file (CLAUDE.md points here)
<tool-name>/         one folder per tool, kebab-case
  README.md          what it does, how to run it, where it came from
  ...                the tool's own files
templates/<lang>/    starting points for a new tool in that language
scripts/check.py     checks every tool folder is well formed and indexed
docs/                notes for other repos that send work here
```

Tools that work together share a folder (`face-stripes/` has both the Python
fix and the Swift program that applies it in Apple Photos).

## Starting a new tool

1. Pick a short kebab-case name for the folder. Look in `README.md` first: if an
   existing tool already does most of the job, extend it instead.
2. Copy the template for the language: `cp -R templates/<lang> <tool-name>`, then
   follow `templates/<lang>/NOTES.md` (it is guidance for you; delete the copy
   from the new folder). Languages with templates: `python`, `swift`, `html`. For
   another language, keep the same shape (one folder, README.md, no build system
   unless it is needed) and add a template once a second tool uses it.
3. Fill in the tool's `README.md` (format below).
4. Add one line for it to the top-level `README.md` under the right heading.
5. Run `uv run scripts/check.py` and fix what it reports.
6. Commit with a message that starts with the tool name: `face-stripes: ...`.

### Defaults, whatever the language

- No setup step for the person running it. Python declares its dependencies
  inline and runs through `uv`; Swift is one `swiftc` command; HTML opens in a
  browser.
- One file where one file will do. Split only when a file stops being readable.
- Runs locally. No accounts, keys or services unless the tool is about them.
- The usage text lives in the tool itself (`--help`, a header comment) and
  matches the README.
- Test it on a real input before calling it done, and say in the commit or the
  summary what you ran it on.

### A tool's README.md

```markdown
# tool-name

One sentence: what it does and for whom.

## Use

    ./tool.py INPUT OUTPUT

## Notes

How it works, settings worth knowing about, known limits.

## Origin

Made for https://github.com/vinayaugustine/blog/issues/14 (or "standalone").
```

The first `# heading` must be the folder name, and the first paragraph after it
is the description `scripts/check.py` compares with the index.

## Work that starts in another repo

Often a tool is asked for while working somewhere else, for example on
`vinayaugustine/blog` issue #14: "build a tool in the tools repo for storygraph
export". The tool belongs **here**, not in the repo the request came from.

- Locally this repo is at `~/dev/tools`. Make the tool there, even when the
  session was started in another repo: use absolute paths, and run git with
  `git -C ~/dev/tools`.
- In a cloud session, or anywhere `~/dev/tools` is missing, clone
  `https://github.com/vinayaugustine/tools`, work on a branch named
  `<tool-name>`, push it and open a pull request there.
- Read the originating issue (`gh issue view 14 -R vinayaugustine/blog`) for
  requirements, sample data and what the output will feed into.
- Put the issue link in the tool's `## Origin` section and in the commit message.
- In the originating repo, change only what uses the tool (a script that calls
  it, docs that say how to run it), and refer to the tool by its path in this
  repo. Do not copy the tool's code there.
- Report back with both: the commit here, and any change there. Comment on the
  issue only if asked.

If neither copy of this repo is reachable, do not quietly build the tool in the
other repo. Say so and stop.

`docs/other-repos.md` has the paragraph other repos put in their own AGENTS.md
to send this kind of work here.

## Git

The repo has two remotes that mirror each other both ways: `origin`
(self-hosted, reachable only from home machines) and GitHub
(`github.com/vinayaugustine/tools`). A push to either one shows up on the
other.

- Locally, commit straight to `main` unless asked for a branch. Push only when
  asked.
- In a cloud session, use a branch and a pull request on GitHub, never a push to
  `main`.
- One tool per commit where possible, message prefixed with the tool name.
