"""The documents name tests and files that exist. See docs/development.md."""
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
SPECS = sorted(ROOT.glob("openspec/specs/*/spec.md"))
DOCS = [*ROOT.glob("*.md"), *ROOT.glob("docs/**/*.md"), *ROOT.glob("openspec/**/*.md")]


def exists(reference):
    """Whether "- Test: ..." names a test, or says that there is none."""
    if reference == "none":
        return True
    if found := re.fullmatch(r"`(tests/\w+\.py)::(test_\w+)`", reference):
        file, test = ROOT / found[1], f"def {found[2]}("
    elif found := re.fullmatch(r'`(worker/[\w.]+\.mjs)` "(.+)"', reference):
        file, test = ROOT / found[1], f'test("{found[2]}"'
    else:
        return False
    return file.exists() and test in file.read_text()


def test_every_scenario_names_its_test():
    assert SPECS
    wrong = []
    for path in SPECS:
        for block in re.split(r"^#### Scenario: ", path.read_text(), flags=re.M)[1:]:
            name, body = block.split("\n", 1)
            body = re.split(r"^#", body, flags=re.M)[0]
            tests = re.findall(r"^- Test: (.+)$", body, re.M)
            if len(tests) != 1 or not exists(tests[0]):
                wrong.append(f"{path.parent.name}: {name}: {tests}")
    assert not wrong


def test_links_between_documents_work():
    broken = []
    for path in DOCS:
        for link in re.findall(r"\]\(([^)\s]+)\)", path.read_text()):
            target = link.split("#")[0]
            if target and "://" not in link and not (path.parent / target).exists():
                broken.append(f"{path.relative_to(ROOT)}: {link}")
    assert not broken
