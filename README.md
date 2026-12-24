# LiveKit voice-agent template

[![Tests](https://github.com/erkin98/livekit-agent-template/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/erkin98/livekit-agent-template/actions/workflows/ci.yml)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue)](LICENSE)

Creates a voice agent, built with [LiveKit Agents](https://docs.livekit.io/agents/). It speaks
Azerbaijani, Russian or English. It can answer common questions, take a booking and take a
message. It reads back what it is about to save, and saves nothing without a clear yes.

You get a small Python project with tests that need no key and no network, type checks, and a CI
workflow for GitHub.

## Make a project

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and Git. Two commands:

    uvx copier copy gh:erkin98/livekit-agent-template my-agent
    cd my-agent && uv sync && uv run pytest

Then follow `README.md` in the new folder. It leads to the first conversation. For that you need a free
LiveKit Cloud project, an Anthropic key and a voice id.

## The questions

    Name of your project
      Voice Agent
    What your project does, in one line (may be empty)
      A voice agent that saves only after a clear yes
    Your name, for the licence and the package (may be empty)
      Aysel Mammadova
    Your email address (may be empty)                  only when you gave a name
      aysel@example.com
    What the agent does for a caller                   choose one or more with the space bar
      ○ Answer common questions
      ○ Take a booking
    » ● Take a message for a person
    Language the agent speaks
    » Azerbaijani
      Russian
      English
    Voice id for that language, from fish.audio (you can choose one later)
      choose-a-voice
    Web address of the project, like https://github.com/me/agent (may be empty)
      https://github.com/aysel/my-agent
    Licence of your new project
    » MIT
      Apache 2.0
      No licence
    Add files that help AI coding tools? (Y/n)         AGENTS.md, CLAUDE.md, .claude/, .mcp.json

## What a project looks like

    main.py               checks the keys, then starts the agent
    src/<your project>/
      agent/              the conversation, and the rule that decides what a yes is
      tools/              one file for each thing the agent can do
      prompts/<language>/ the instructions and the fixed sentences
      models/             speech recognition, language model, voice
      storage/            the only code that saves
      utils/              settings, and the filter that hides private fields and phone numbers in the log
      facts.md            what the agent may tell callers, if it answers questions
    tests/                whole calls with made-up speech and a made-up model

## Update a project

Commit your work, then run this in the project:

    uvx copier update

It brings the changes of the newest release and keeps your own. It asks the questions again with your
earlier answers filled in, so you can also change an answer, for example the language.

## Work on the template

    uvx --with copier --with pyyaml pytest tests

The tests make projects and run the checks in them, so they take many minutes. The two update tests
need two releases: Git tags like `v0.1.0`.

[CHANGELOG.md](CHANGELOG.md) lists the releases.

## Licence

[MIT](LICENSE). A new project contains code of this template, so it gets a `THIRD_PARTY_NOTICES.md` with this
licence: keep that file. Your own code is yours, under the licence you choose in the questions.
