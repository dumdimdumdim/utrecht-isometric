import json, sys, collections
for f in sys.argv[1:]:
    S = json.load(open(f)); g = collections.defaultdict(list)
    for r in S: g[r[0].split('_')[-1].rstrip('0123456789')].append(abs(r[6]))
    print(f, {k: (len(v), 'median %.0f' % sorted(v)[len(v)//2], '>15: %d' % sum(x > 15 for x in v), '>25: %d' % sum(x > 25 for x in v)) for k, v in g.items()})
