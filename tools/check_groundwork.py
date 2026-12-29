"""Read a pinned local Git snapshot. No repository code or model is run."""
from pathlib import Path
import argparse, json, subprocess, hashlib, os
from collections import defaultdict

REV = 'b91ab7d8a241d04172f8a6e4b4c4bc75bcdacd54'
ROOT = os.environ.get('GROUNDWORK_REPO', '../../Groundwork/groundwork')
BASE = 'docs/phase2/continuation/'

def require(condition, message):
    if not condition:
        raise ValueError(message)

def inspect(root):
    report = {'revision': REV, 'sources': {}}
    cohorts = []
    for name, expected in [('data/1.5b.trace.jsonl',256),('data/7b.trace.jsonl',246),('runtime.trace.jsonl',49)]:
        raw = subprocess.check_output(['git','-C',str(root),'show',REV+':'+BASE+name])
        rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
        require(len(rows)==expected, name+' row count')
        trees = defaultdict(dict)
        for row in rows:
            tree = trees[row['trace']]
            require(row['span'] not in tree, name+' duplicate span')
            tree[row['span']] = row
        report['sources'][name] = dict(records=len(rows), trace_ids=len(trees), sha256=hashlib.sha256(raw).hexdigest())
        if name.startswith('runtime'):
            require(all(r['stage'] in ('guest','checks.independent') for r in rows),'runtime stage')
            report['runtime_records'] = len(rows)
            continue
        cases = set()
        for tree in trees.values():
            roots = [r for r in tree.values() if not r['parent']]
            require(len(roots)==1 and roots[0]['stage']=='solve', 'solver root')
            case = (roots[0]['task_id'], roots[0]['target_sha'])
            cases.add(case)
            for r in tree.values():
                require((r['task_id'],r['target_sha'])==case,'mixed case')
                seen=set()
                while r['parent']:
                    require(r['parent'] in tree and r['parent'] not in seen,'missing or cyclic parent')
                    seen.add(r['parent'])
                    r=tree[r['parent']]
        require(len(cases)==len(trees)==25,'expected 25 distinct tasks per model')
        cohorts.append(cases)
    require(cohorts[0]==cohorts[1],'unpaired task revisions')
    report['paired_tasks']=len(cohorts[0])
    report['solver_runs']=sum(map(len,cohorts))
    return report

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--repo',type=Path,default=Path(ROOT))
    print(json.dumps(inspect(parser.parse_args().repo),indent=2))
