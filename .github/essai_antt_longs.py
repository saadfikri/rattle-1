"""Builds one part of antt's long tests, runs each one alone and writes its result, time and peak memory. For a trial only."""
import json, os, re, resource, subprocess, sys, time
from pathlib import Path

kind, part = sys.argv[1].split("-")
part = int(part) - 1
PARTS = 4
if kind == "programs":
    text = Path("devloop.sh").read_text()
    names = re.search(r"^LANDING_SKIP=\((.*?)\)", text, re.M | re.S).group(1).split()
    assert len(names) == 12, names
    todo = [n.split(":") for n in names][part::PARTS]
    scopes = [["-p", p, "--test", t] for p, t in todo]
else:
    text = Path("tools/par-tests/landing-skip-tests.txt").read_text()
    names = [l for l in text.splitlines() if re.match("[a-z]", l)]
    assert len(names) == 26, len(names)
    todo = names[part::PARTS]
    scopes = [["-p", "antt-elab", "--lib"]]

programs, start = [], time.time()
for scope in scopes:
    out = subprocess.run(["cargo", "test", "--locked", "--no-run", "--message-format=json-render-diagnostics", *scope],
                         stdout=subprocess.PIPE, text=True, check=True).stdout
    found = [d for d in map(json.loads, out.splitlines()) if d.get("executable") and d.get("profile", {}).get("test")]
    assert len(found) == 1, found
    programs.append((found[0]["executable"], os.path.dirname(found[0]["manifest_path"])))
rows, bad = [f"build: {time.time() - start:.0f} s", ""], 0
runs = ([(t, exe, home, []) for (_, t), (exe, home) in zip(todo, programs)] if kind == "programs"
        else [(n, *programs[0], ["--ignored", "--exact", n]) for n in todo])
for name, exe, home, words in runs:
    start = time.time()
    done = subprocess.run([exe, *words], cwd=home, env={**os.environ, "CARGO_MANIFEST_DIR": home},
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    took = time.time() - start
    counts = re.findall(r"^test result: .*", done.stdout, re.M)
    ran = sum(int(n) for n in re.findall(r"(\d+) passed", " ".join(counts)))
    ok = done.returncode == 0 and ran > 0
    bad += not ok
    peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024
    rows.append(f"{'ok  ' if ok else 'FAIL'} {took:7.1f} s  passed={ran} status={done.returncode} peak so far {peak} MiB  {name}")
    print(rows[-1], flush=True)
    if not ok:
        print(done.stdout[-6000:], flush=True)
print("\n".join(rows))
Path(os.environ["GITHUB_STEP_SUMMARY"]).write_text("```text\n" + "\n".join(rows) + "\n```\n")
sys.exit(bool(bad))
