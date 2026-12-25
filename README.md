# livekit-agent-template

[![Tests](https://github.com/erkin98/livekit-agent-template/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/erkin98/livekit-agent-template/actions/workflows/ci.yml)

A [Copier](https://copier.readthedocs.io) template for LiveKit voice agents in Python.

## Use

You need [uv](https://docs.astral.sh/uv/) and Git.

```bash
uvx copier copy https://github.com/erkin98/livekit-agent-template my-agent
```

It asks a few questions and creates the project. The project's own README says how to run it.

## Questions

| Question | Choices |
|-|-|
| What the agent does | answer questions, take bookings, take messages (one or more) |
| Language | English, Azerbaijani, Russian; a new project can add others |
| Voice | a voice id, can be chosen later |
| Licence | MIT, Apache 2.0, none |
| Files for AI coding tools | yes, no |
| Name, description, author, repository | text |

## What you get

- A voice agent that saves a booking or message only after a clear yes
- Tests that play whole calls, without a key
- Type checks and a GitHub workflow

![The files of a new project as a tree, and what each file and folder does.](docs/structure.svg)

This is a project with all three abilities.

To talk to it you need a LiveKit project and an Anthropic key.

## Update a project

Commit your work first, then:

```bash
uvx copier update
```

Your changes are merged with the new version. A file that the new version or a new answer no longer has is deleted,
also when you changed it. So look at `git status` afterwards for conflicts and deleted files.

## Licence

[MIT](LICENSE)
