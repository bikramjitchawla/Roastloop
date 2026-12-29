"""Which models a run uses, and how a person changes them."""
import tomllib

import pytest

from roastloop import cli, config, demo, models


@pytest.fixture
def file(lab, steps):
    return demo.project(lab.folder / "p", steps, {"a.py": "", "test_a.py": demo.TEST.replace("from stats import average", "average = lambda x: 2")})


def test_the_defaults_reach_the_agents(lab, steps):
    lab.start(steps)
    for c in lab.calls("claude"):
        assert c["argv"][c["argv"].index("--model") + 1] == "claude-opus-5-6" and c["argv"][c["argv"].index("--effort") + 1] == "medium"
    for c in lab.calls("codex"):
        assert c["argv"][c["argv"].index("--model") + 1] == "gpt-6.3-astra" and 'model_reasoning_effort="medium"' in c["argv"]


def test_changing_a_model_keeps_the_rest_of_the_file(file, capsys):
    text = file.read_text().replace("[claude]\n", '[claude]   # mine\nbuild_model = "opus"   # writes\n')
    file.write_text(text + "\n[limits]\nfix_rounds = 2   # enough\n")
    before = tomllib.loads(file.read_text())
    assert cli.main(["models", str(file), "--build", "sonnet", "--review", "gpt-6.2-sol", "--codex-effort", "high"]) == 0
    after = file.read_text()
    assert 'build_model = "sonnet"   # writes' in after and "# enough" in after and "[claude]   # mine" in after
    before["claude"]["build_model"] = "sonnet"
    before["codex"] |= {"model": "gpt-6.2-sol", "effort": "high"}
    assert tomllib.loads(after) == before


@pytest.mark.parametrize("args, why", [(["--review", "gpt-9"], "does not offer"), (["--review", "secret-one"], "does not offer"), (["--codex-effort", "max"], "no effort"),
                                       (["--claude-effort", "huge"], "must be one of"), (["--build", "--dangerous"], ""), (["--build", 'x" y'], "not a model")])
def test_a_wrong_name_changes_nothing(file, capsys, args, why):
    before = file.read_text()
    try:
        assert cli.main(["models", str(file), *args]) == 2 and why in capsys.readouterr().err
    except SystemExit as e:
        assert e.code == 2
    assert file.read_text() == before


def test_choosing_at_the_terminal(file, person, capsys):
    person("3", "", "4", "2", "9", "1")     # fable, keep, high, the second Codex model, a number that is not there, low
    assert cli.main(["models", str(file)]) == 0
    p = config.load(file)
    assert (p.claude.design_model, p.claude.build_model, p.claude.effort) == ("fable", "claude-opus-5-6", "xhigh")
    assert (p.codex.model, p.codex.effort) == ("gpt-6.2-sol", "low")


def test_models_for_one_run_leave_the_file_alone(lab, file, capsys):
    before = file.read_text()
    p = models.apply(config.load(file), {"design": "fable", "review": "gpt-6.2-sol"})
    assert p.claude.design_model == "fable" and p.codex.model == "gpt-6.2-sol" and file.read_text() == before


def test_doctor_names_a_model_that_codex_does_not_have(file, capsys):
    file.write_text(file.read_text().replace("[codex]\n", '[codex]\nmodel = "gpt-1"\n'))
    assert cli.main(["doctor", str(file)]) == 1 and "does not offer the model gpt-1" in capsys.readouterr().out
