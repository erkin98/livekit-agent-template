# Changelog

## 0.1.2

- Other people in the room no longer get the transcripts and can no longer send text to the agent. LiveKit's Agent
  Console therefore shows no events.
- Two callers whose numbers differ only in the area code are no longer taken for one. Saved records keep working.
- A booking asks what is booked ("a haircut", "a table for four") instead of how many people. **If you translated the
  prompts into another language, write `{service}` instead of `{people}` in its `lines.toml`**; until then no booking
  works, and `uv run pytest` fails.
- English is the first language to choose. Existing projects keep theirs.
- `lk agent dev` works without a LiveKit key in `.env`.
- The README says what a booking does not check, how personal details are kept, which languages the voice speaks, how
  `lk agent dev` finds rooms, and what the log says about a wrong Anthropic key.
- The template's README has a picture of the project structure and says what an update deletes.

## 0.1.1

The template is now under the MIT licence. New projects get its notice in `THIRD_PARTY_NOTICES.md` and a link in the
README.

## 0.1.0

First release.
