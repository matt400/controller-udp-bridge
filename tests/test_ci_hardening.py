"""CI and the HIDMaestro download: workflows run with a read-only token and pinned actions; only https:// is fetched.

A tag of a third-party action can be moved to other code, and checkout keeps the job's token in .git/config for every
later step; the workflows therefore pin actions to commit SHAs, drop the stored credentials and ask for a read-only
token. ruff carries the bandit rules that guard the code-execution patterns the security audit removed. rx_hm_update._get
runs as administrator, and urlopen would also read file:// or ftp:// URLs.
    python3 tests/test_ci_hardening.py receiver"""
import glob, os, re, sys, tomllib
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import urllib.error
import rx_hm_update

from chk import check, fails

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

flows = sorted(glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml")))
check(len(flows) >= 2, f"workflows found ({len(flows)})")
for path in flows:
    name = os.path.basename(path)
    with open(path, encoding="utf-8") as f:
        text = f.read()
    check(re.search(r"^permissions:\n  contents: read\n", text, re.M) is not None, f"{name}: read-only token for every job")
    check("pull_request_target" not in text, f"{name}: no pull_request_target (a PR from a fork would get the repo token)")
    check("${{ secrets." not in text, f"{name}: no secrets")
    # a ": " inside an unquoted plain scalar breaks the YAML and GitHub silently runs nothing (no PyYAML here: a line check)
    bad_yaml = [m for m in re.findall(r"^\s*-? ?(?:name|run): ([^\"'|>].*)$", text, re.M) if ": " in m or m.rstrip().endswith(":")]
    check(not bad_yaml, f"{name}: no unquoted ': ' in a name or a one-line run ({bad_yaml})")
    uses = re.findall(r"uses:\s*(\S+)", text)
    loose = [u for u in uses if not re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", u)]
    check(uses and not loose, f"{name}: every action pinned to a commit SHA ({loose})")
    for m in re.finditer(r"uses:\s*actions/checkout@\S+[^\n]*\n((?:\s{8,}.*\n)*)", text):
        check("persist-credentials: false" in m.group(1), f"{name}: checkout without stored credentials")

with open(os.path.join(ROOT, ".github", "dependabot.yml"), encoding="utf-8") as f:
    dep = f.read()
check("package-ecosystem: github-actions" in dep and "interval: weekly" in dep, "Dependabot updates the pinned actions weekly")
for folder in ("/receiver", "/sender"):
    check(re.search(rf"package-ecosystem: pip\n\s+directory: {folder}\n", dep) is not None, f"Dependabot watches the pip pins in {folder}")
with open(os.path.join(ROOT, ".github", "workflows", "audit.yml"), encoding="utf-8") as f:
    audit = f.read()
check("pip install --require-hashes -r tools/ci/pip-audit.txt" in audit and "-r receiver/requirements.txt -r sender/requirements.txt" in audit
      and "schedule:" in audit, "pip-audit (hash-pinned) checks both locks, also weekly")

with open(os.path.join(ROOT, "pyproject.toml"), "rb") as f:
    select = set(tomllib.load(f)["tool"]["ruff"]["lint"]["select"])
want = {"S102", "S301", "S302", "S307", "S310", "S324", "S501", "S506", "S602", "S604", "S605", "S608", "S609", "S612", "S701"}
check(want <= select, f"ruff enforces the bandit rules ({sorted(want - select)} missing)")

opened = []
real = urllib.request.urlopen
urllib.request.urlopen = lambda req, timeout=None: opened.append(req.full_url)
try:
    for url in ("file:///C:/Windows/win.ini", "file://host/share/x", "ftp://host/x", "http://github.com/x", "HTTPS://x"):
        try:
            rx_hm_update._get(url)
            check(False, f"{url} refused")
        except urllib.error.URLError as e:
            check(isinstance(e, OSError), f"{url} refused with an OSError the callers already handle")
    check(not opened, f"nothing opened ({opened})")
    rx_hm_update._get("https://github.com/x")
    check(opened == ["https://github.com/x"], "https:// still opened")
finally:
    urllib.request.urlopen = real

sys.exit(1 if fails else 0)
