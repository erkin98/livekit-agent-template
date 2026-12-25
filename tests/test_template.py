"""Generates projects and runs their own checks. Needs copier, pyyaml, pytest, git and uv."""

import ast
import json
import re
import subprocess
import tomllib
from pathlib import Path

import pytest
import yaml
from copier import run_copy, run_update

TEMPLATE = Path(__file__).parents[1]
ABILITIES = ["question", "booking", "message"]
FULL = {
    "abilities": ABILITIES,
    "licence": "Apache-2.0",
}
# Every character that could break TOML, Python, Markdown or the template language.
AWKWARD = {
    **FULL,
    "project_name": 'Kafe "Dəniz" & <b> \\ {{ x }} {% y %} 🎉',
    "description": "Книга \"заказов\" & <b> 'ə' \\new {{ x }} {% y %} {# z #} 🎉" + " long" * 100,
    "author_name": 'Ayşəl "Ay" O\'Neil \\ <x> {{ x }}, 🎉',
    "author_email": "o'neil+x@example.az",
    "voice": "a" * 80,
    "repository": "https://git.example.az:8443/~ay/b%20c.git",
}
EMPTY = {"description": "", "author_name": "", "repository": ""}
AI_FILES = {"AGENTS.md", "CLAUDE.md", ".claude", ".mcp.json"}
COMMENT = {
    ".py": "# mine",
    ".toml": "# mine",
    ".yml": "# mine",
    ".md": "mine",
    "": "# mine",
}

PKG = "src/voice_agent_app/"
AGENT, ASK = PKG + "agent/agent.py", PKG + "tools/read_back.py"
RULE, STORE = PKG + "agent/save_rule.py", PKG + "storage/store.py"
BOOKING, REDACT = PKG + "tools/booking.py", PKG + "utils/redact.py"
# Each row: one protection taken away, and the shipped test that has to fail then.
BREAKS = {
    "not heard over the read-back": (
        AGENT,
        '"discard_audio_if_uninterruptible": False',
        '"discard_audio_if_uninterruptible": True',
        "sent_as_sound",
    ),
    "no greeting first": (
        AGENT,
        'self.session.say(lines()["greeting"])',
        "pass",
        "greets_the_caller_first",
    ),
    "yes over the last word saves": (
        RULE,
        'return "save" if began >= question.asked_at else "ask again"',
        'return "save"',
        "begun_over_the_last_word",
    ),
    "no start time saves at once": (
        RULE,
        '"save" if question.asked_twice else "ask again"',
        '"save"',
        "without_a_start_time",
    ),
    "failed voice still asks": (
        ASK,
        'if spoken is None or spoken.type != "message" or spoken.interrupted:',
        "state.question = Question(draft, 0.0)\n    if False:",
        "nobody_heard",
    ),
    "later sentence keeps the question": (
        AGENT,
        "self.state.question = None  # whatever",
        "pass  # whatever",
        "later_sentence",
    ),
    "silence after an early yes": (AGENT, " and self.state.too_early:", " and False:", "second_question"),
    "silence after a failed model": (AGENT, 'self.session.on("error", self._model_failed)', "pass", "model_that_fails"),
    "two tools at once": (
        PKG + "models/llm.py",
        "parallel_tool_calls=False",
        "parallel_tool_calls=True",
        "one_tool",
    ),
    "an empty line hides a key": (
        "main.py",
        "not os.environ.get(key)",
        "key not in os.environ",
        "key_files",
    ),
    "silence after a failed voice": (
        ASK,
        'session.say(says["not_heard"])',
        "pass",
        "nobody_heard",
    ),
    "a long read-back is cut": (
        ASK,
        "PATIENCE + PER_CHARACTER * len(text)",
        "PATIENCE",
        "long_read_back",
    ),
    "empty details accepted": (ASK, "if not any(map(str.isalnum, value))", "if False", "missing_details"),
    "saved but not heard": (ASK, "if not await is_heard_whole", "if False and await is_heard_whole", "not_hear_whole"),
    "an early objection gets no answer": (
        ASK,
        "if context.speech_handle.interrupted:",
        "if False:",
        "early_in_a_long",
    ),
    "records in another folder": ("main.py", 'Store(HERE / "data")', "Store()", "what_main_passes"),
    "past dates accepted": (BOOKING, "time <= datetime.now()", "False", "make_no_sense"),
    "a bad log call breaks the caller": (REDACT, "except Exception:", "except OSError:", "badly_written"),
    "typed text on": (
        "main.py",
        "text_input=False",
        "text_input=True",
        "what_main_passes",
    ),
    "no time limit": (
        ASK,
        "asyncio.wait_for(handle.wait_for_playout(), PATIENCE + PER_CHARACTER * len(text))",
        "handle.wait_for_playout()",
        "hangs",
    ),
    "booked twice": (STORE, "raise AlreadyBooked", "pass", "booked_once"),
    "correction adds a booking": (
        ASK,
        "draft = replace(draft, id=saved.id)",
        "pass",
        "correction_after_saving",
    ),
    "keys only under __main__": (
        "main.py",
        "if missing := [key for key in KEYS if not os.getenv(key)]:",
        'if __name__ == "__main__" and (missing := [k for k in KEYS if not os.getenv(k)]):',
        "missing_key",
    ),
    "call recorded": ("main.py", "record=False", "record=True", "what_main_passes"),
    "turn setting not passed": (
        "main.py",
        "turn_handling=TURN_HANDLING,",
        "",
        "what_main_passes",
    ),
    "no filter in the setup": (
        "main.py",
        "redact.install()  # here",
        "pass  # here",
        "setup_puts_the_log_filter",
    ),
    "a question in Arabic is a yes": (
        RULE,
        '"QUESTION MARK" in unicodedata.name(c, "")',
        'c == "?"',
        "only_agreement",
    ),
    "a request ends with the agent": (
        PKG + "models/llm.py",
        'turns[-1:] == ["assistant"]',
        "False",
        "own_words",
    ),
    "a corrected booking blocks its old time": (
        STORE,
        "do update set data = excluded.data",
        "do nothing",
        "frees_its_old_time",
    ),
    "a corrected booking blocks itself": (
        STORE,
        ' and id != ?"',
        ' and ? != 0"',
        "correction_after_saving_changes_the_record",
    ),
    "any language is recognised": (
        PKG + "models/stt.py",
        '"language_hints_strict": True',
        '"language_hints_strict": False',
        "get_the_language",
    ),
    "no filter at the call": (
        "main.py",
        "redact.install()  # again",
        "pass  # again",
        "added_after_the_setup",
    ),
}


def sh(cwd, *cmd):
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True).stdout


def tags():
    return sh(TEMPLATE, "git", "tag", "--sort=v:refname", "--list", "v*").split()


def copy(folder, answers, ref="HEAD"):
    run_copy(str(TEMPLATE), folder, data=answers, defaults=True, vcs_ref=ref, quiet=True)
    kept = yaml.safe_load((folder / ".copier-answers.yml").read_text())
    assert answers.items() <= kept.items(), "Copier ignores answers to unknown questions"
    sh(folder, "git", "init", "-q")
    commit(folder)


def commit(folder):
    sh(folder, "git", "add", "-A")
    sh(folder, "git", "commit", "-qm", "work", "--allow-empty")


def check(folder):
    sh(folder, "uv", "sync", "-q")
    for tool in ("ruff check .", "ruff format --check .", "mypy", "pytest -q"):
        sh(folder, "uv", "run", *tool.split())


def mark(folder):
    """Edit every file as a user would, and return what must survive."""
    names = [n for n in sh(folder, "git", "ls-files").splitlines() if n != ".copier-answers.yml"]
    for name in names:
        path = folder / name
        if path.suffix == ".json":
            path.write_text(
                json.dumps({**json.loads(path.read_text()), "mine": 1}, indent=2) + "\n"
            )
        else:
            text = path.read_text()
            if path.suffix == ".py" and text:
                text += "\n\n"  # ruff wants two empty lines after a function
            path.write_text(text + COMMENT.get(path.suffix, "# mine") + "\n")
    commit(folder)
    return names


def lost(folder, names):
    return [n for n in names if not (folder / n).exists() or "mine" not in (folder / n).read_text()]


def conflicts(folder):
    paths = [folder / n for n in sh(folder, "git", "ls-files").splitlines()]
    return [p.name for p in paths if p.exists() and "<<<<<<<" in p.read_text()]


def update(folder, **answers):
    run_update(folder, data=answers, defaults=True, overwrite=True, vcs_ref="HEAD", quiet=True)


@pytest.mark.parametrize(
    "answers",
    [
        {},
        FULL,
        {**FULL, "language": "ru"},
        {**FULL, "language": "az"},
        {"abilities": ["question"]},
        {"project_name": "Bakı Restoran Sifariş Köməkçisi " + "Demo" * 4},
    ],
    ids=["defaults", "everything", "Russian", "Azerbaijani", "questions", "long name"],
)
def test_a_new_project_passes_its_own_checks(tmp_path, answers):
    copy(tmp_path, answers)
    check(tmp_path)


@pytest.mark.parametrize("name", ["123 Bot", "Голосовой бот", "", "a" * 51])
def test_impossible_names_are_refused(tmp_path, name):
    with pytest.raises(ValueError):
        copy(tmp_path / "new", {"project_name": name})
    assert not (tmp_path / "new").exists()


@pytest.mark.parametrize(
    ("question", "answer"),
    [
        ("project_name", "Two\nlines"),
        ("description", "Two\nlines"),
        ("description", "a\x07bell"),
        ("description", "   "),
        ("author_name", "Two\nlines"),
        ("author_name", " "),
        ("author_email", "aysel"),
        ("author_email", "aysel@example"),
        ("author_email", "a..b@example.az"),
        ("author_email", "ayşəl@example.az"),
        ("author_email", "a@example.az\n"),
        ("abilities", []),
        ("voice", ""),
        ("voice", 'a"b'),
        ("voice", "fishaudio/s3-pro:abc"),
        ("voice", "a" * 81),
        ("repository", "github.com/me/my-agent"),
        ("repository", "git@github.com:me/my-agent.git"),
        ("repository", "ftp://example.az/a"),
        ("repository", "https://me:secret@example.az/a"),
        ("repository", 'https://example.az/"a'),
        ("repository", "https://example.az/a\n"),
    ],
)
def test_answers_that_cannot_work_are_refused(tmp_path, question, answer):
    answers = {"author_name": "Aysel", question: answer}
    with pytest.raises(ValueError, match=f"question '{question}'"):
        copy(tmp_path / "new", answers)
    assert not (tmp_path / "new").exists()


def package(folder):
    return tomllib.loads((folder / "pyproject.toml").read_text(encoding="utf-8"))["project"]


def test_awkward_answers_arrive_unchanged_and_survive_an_update(tmp_path):
    copy(tmp_path, AWKWARD)
    update(tmp_path, licence="MIT")
    assert not conflicts(tmp_path)
    made = package(tmp_path)
    assert made["description"] == AWKWARD["description"]
    assert made["authors"] == [{"name": AWKWARD["author_name"], "email": AWKWARD["author_email"]}]
    assert made["urls"] == {"Repository": AWKWARD["repository"]}
    readme = (tmp_path / "README.md").read_text(encoding="utf-8").replace("&lt;", "<")
    for question in ("project_name", "description", "author_name", "repository"):
        assert AWKWARD[question] in readme
    assert f"Copyright (c) {AWKWARD['author_name']}\n" in (tmp_path / "LICENSE").read_text()
    check(tmp_path)


@pytest.mark.parametrize("licence", ["MIT", "Apache-2.0"])
def test_the_licence_names_the_author_if_there_is_one(tmp_path, licence):
    nobody = {
        "MIT": "(c) The Voice Agent authors",
        "Apache-2.0": "[yyyy] [name of copyright owner]",
    }
    copy(tmp_path, {"licence": licence, "author_name": "Aysel"})
    assert re.search(r"Copyright (\(c\) )?Aysel\n", (tmp_path / "LICENSE").read_text())
    commit(tmp_path)
    update(tmp_path, author_name="")
    assert f"Copyright {nobody[licence]}\n" in (tmp_path / "LICENSE").read_text()


def test_the_picture_in_the_readme_shows_the_real_files(tmp_path):
    copy(tmp_path, {"abilities": ABILITIES})
    source = next((tmp_path / "src").iterdir())
    picture = (TEMPLATE / "docs/structure.svg").read_text()
    language = next((source / "prompts").iterdir()).name
    shown = [
        path.replace("&lt;your_package&gt;", source.name).replace("&lt;language&gt;", language)
        for path in re.findall(r'data-path="([^"]+)"', picture)
    ]
    assert [path for path in shown if not (tmp_path / path).exists()] == []
    code = [p.relative_to(tmp_path).as_posix() for p in source.rglob("*") if p.is_file() and p.name != "__init__.py"]
    assert [path for path in code if path not in shown] == []


@pytest.mark.parametrize("abilities", [["question"], ["message"], ABILITIES], ids="-".join)
def test_empty_answers_leave_no_trace(tmp_path, abilities):
    copy(tmp_path, {**EMPTY, "abilities": abilities, "licence": "none"})
    assert not {"description", "authors", "urls"} & package(tmp_path).keys()
    readme = (tmp_path / "README.md").read_text()
    assert not re.search("Author|Source code|Licence", readme)
    assert not re.search(r"[^\n]\n#", readme), "a heading needs an empty line before it"
    for name in ("README.md", "pyproject.toml", "AGENTS.md"):
        assert "\n\n\n" not in (tmp_path / name).read_text()
    assert not (tmp_path / "LICENSE").exists()
    # the template's own licence asks for this, whatever the answers are
    notice = " ".join((tmp_path / "THIRD_PARTY_NOTICES.md").read_text().split())
    assert " ".join((TEMPLATE / "LICENSE").read_text().split()) in notice


def test_the_files_for_ai_tools_come_and_go(tmp_path):
    def there():
        return {path.name for path in tmp_path.iterdir()} & AI_FILES

    copy(tmp_path, {"ai_files": False})
    assert not there()
    update(tmp_path, ai_files=True)
    assert there() == AI_FILES
    commit(tmp_path)
    update(tmp_path, ai_files=False)
    assert not there()


def test_new_answers_keep_every_edit(tmp_path):
    copy(tmp_path, FULL)
    names = mark(tmp_path)
    update(tmp_path, description="Takes bookings", author_name="Aysel", repository="https://a.az/b")
    assert not lost(tmp_path, names) and not conflicts(tmp_path)
    assert package(tmp_path)["description"] == "Takes bookings"


@pytest.mark.parametrize("name", ["OpenAI", "Anthropic", "Pytest", "Logging", "Səs köməkçisi"])
def test_awkward_names_install_and_import(tmp_path, name):
    copy(tmp_path, {"project_name": name})
    sh(tmp_path, "uv", "sync", "-q")
    sh(
        tmp_path,
        "uv",
        "run",
        "pytest",
        "-q",
        "tests/test_tools.py",
        "tests/test_main.py",
    )


@pytest.mark.skipif(len(tags()) < 2, reason="needs two releases")
def test_an_update_keeps_every_edit(tmp_path):
    copy(tmp_path, FULL, ref=tags()[-2])
    names = mark(tmp_path)
    update(tmp_path)
    assert not lost(tmp_path, names)


@pytest.mark.skipif(len(tags()) < 2, reason="needs two releases")
def test_an_update_of_an_untouched_project_has_no_conflicts(tmp_path):
    copy(tmp_path, FULL, ref=tags()[-2])
    update(tmp_path)
    assert not conflicts(tmp_path)
    check(tmp_path)


def test_the_example_file_names_every_key():
    main = (TEMPLATE / "template/main.py.jinja").read_text()
    keys = ast.literal_eval(re.search(r"^KEYS = (.+)$", main, re.MULTILINE)[1])
    example = (TEMPLATE / "template/.env.example").read_text()
    assert set(keys) <= {line.partition("=")[0] for line in example.splitlines()}


@pytest.mark.parametrize("answer", [{"language": "az"}, {"abilities": ABILITIES}], ids=str)
def test_a_new_answer_keeps_the_voice_you_set(tmp_path, answer):
    copy(tmp_path, {})
    config = tmp_path / PKG / "utils/config.py"
    config.write_text(config.read_text().replace('"choose-a-voice"', '"my-voice"'))
    commit(tmp_path)
    update(tmp_path, **answer)
    assert not conflicts(tmp_path)
    assert 'VOICE = "my-voice"' in config.read_text()


def test_every_language_has_the_same_lines():
    files = list(TEMPLATE.glob("template/src/*/prompts/*/lines.toml"))
    keys = [tomllib.loads(f.read_text(encoding="utf-8")).keys() for f in files]
    assert len(keys) == 3 and keys[0] == keys[1] == keys[2]


def test_the_language_can_change_and_an_ability_can_be_dropped(tmp_path):
    copy(tmp_path, {**FULL, "language": "ru"})
    update(tmp_path, language="az", abilities=["message"])
    assert [p.name for p in tmp_path.glob("src/*/prompts/*")] == ["az"]
    assert not conflicts(tmp_path)
    check(tmp_path)


@pytest.fixture(scope="session")
def project(tmp_path_factory):
    folder = tmp_path_factory.mktemp("breaks")
    copy(folder, FULL)
    sh(folder, "uv", "sync", "-q")
    return folder


@pytest.mark.parametrize(("file", "old", "new", "test"), BREAKS.values(), ids=BREAKS)
def test_a_broken_protection_fails_a_shipped_test(project, file, old, new, test):
    path = project / file
    text = path.read_text()
    assert text.count(old) == 1, "the template changed: bring this break up to date"
    path.write_text(text.replace(old, new))
    try:
        run = subprocess.run(
            ["uv", "run", "pytest", "-q", "-k", test],
            check=False,
            cwd=project,
            capture_output=True,
            timeout=300,
        )
    finally:
        path.write_text(text)
    # 1 means a test failed; 5 would mean that no test has that name any more
    assert run.returncode == 1, run.stdout.decode()
