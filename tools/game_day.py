"""Daily game-day runbook (used by the scheduled task "smp-game-day").
  python3 tools/game_day.py prep            -> sims the next game day N, checks it, prints the recap prompt (facts)
  python3 tools/game_day.py stage <recap.json> "<start ISO -05:00>" [--no-publish]
                                            -> merges recap N, stages day N live from <start>, commits, pushes, publishes
N = 1 + the highest game with a recap in data/cal/recaps-all.json. Refuses past Game 36 (playoffs are not built)."""
import json, os, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
ALL = 'data/cal/recaps-all.json'
SECRET = os.path.expanduser('~/Code/rome-kits/Knowledge/Sports/Basketball/SMP III/pool/secret/smp3_ratings.json')
ENV = {**os.environ, 'PATH': os.path.expanduser('~/.local/node24/bin') + ':' + os.environ['PATH']}
run = lambda *a, env=ENV, **k: subprocess.run(a, check=True, env=env, **k)
recaps = json.load(open(ALL))
N = 1 + max(int(k) for k in recaps if k.isdigit())
assert N <= 36, f'Game {N}: regular season is over, nothing to stage'
gkey = lambda n: {g['gid']: tuple((t['tid'], t['pts']) for t in g['teams']) for g in json.load(open(f'data/day{n}.json'))['games']}

if sys.argv[1] == 'prep':
    run('node', 'engine/sim_half.mjs', os.path.expanduser('~/Code/zengm-smp3'), SECRET, f'data/day{N}.json', str(N),
        env={**ENV, 'SEED': '2027', 'ROSTERS': 'engine/rosters.json', 'RAW': '1'}, stdout=subprocess.DEVNULL)
    old, new = gkey(N - 1), gkey(N)
    assert all(new[g] == v for g, v in old.items()), 'earlier games changed: determinism broken, stop'
    assert len(new) - len(old) == 5, f'expected 5 new games, got {len(new) - len(old)}'
    d = json.load(open(f'data/day{N}.json')); ab = [t['abbrev'] for t in d['teams']]
    sizes = sorted(sum(1 for p in d['players'] if p['tid'] == t) for t in range(10))
    assert sizes == [12] * 10, f'roster sizes changed: {sizes}'
    run(sys.executable, 'tools/make_site_data.py', f'data/day{N}.json', stdout=subprocess.DEVNULL)
    print(f'GAME {N} simulated and checked.'); sys.stdout.flush()
    run(sys.executable, 'tools/recap_prompt.py', str(N))

elif sys.argv[1] == 'stage':
    new = json.load(open(sys.argv[2])); new = new.get(str(N), new)
    assert {'headline', 'dek', 'games'} <= set(new) and len(new['games']) == 5, 'recap needs headline, dek and 5 games'
    assert os.path.exists(f'data/day{N}.json'), 'run prep first'
    recaps[str(N)] = new; json.dump(recaps, open(ALL, 'w'), ensure_ascii=False, indent=1)
    site = json.load(open('site/data/recaps.json')); site.update(recaps)
    json.dump(site, open('site/data/recaps.json', 'w'), ensure_ascii=False, indent=1)
    run(sys.executable, 'tools/make_slate.py', str(N), sys.argv[3])
    if '--no-publish' not in sys.argv:
        run('git', 'add', 'site/data')
        run('git', 'commit', '-qm', f'Game {N} staged live from {sys.argv[3]}\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>')
        run('git', 'push', '-q'); run('tools/publish_main.sh', stdout=subprocess.DEVNULL)
        print(f'GAME {N} published, live from {sys.argv[3]}')
