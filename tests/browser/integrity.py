"""Independent reconciliation of public cohort, dates, geographic join and privacy boundary."""
from pathlib import Path
import collections,json,sys,re
root=Path(sys.argv[1])
def load(name):
    return json.loads((root/name).read_text())
data=load('data.json')
atlas=load('history.json')
ids={r['id']:r for r in data['items']}
assert len(ids)==len(data['items'])
assert set(ids)=={r['latestId'] for r in atlas}
assert all(data['aliases'].get(r['id'],r['id'])==r['latestId'] for r in atlas)
assert not any(set(x).intersection({'body','posterFacts','guideFacts','external_id','media_json','outbox','notes','raw','model','apiKey'}) for x in ids.values())
for x in ids.values():
    assert not (set(x['programs']) & set(x['excludedPrograms']))
    assert set(x['preferredPrograms']) <= set(x['programs'])
    for kind in ('applyUrl','guideUrl'):
        if x[kind]:
            assert re.match('^https://',x[kind])
    if x['applyUrl']:
        assert x['applyUrl'] != x['guideUrl']
        assert not re.search('guidebook|bukupanduan',x['applyUrl'],re.I)
    assert (root/'oprec'/x['id']/'index.html').is_file()
regions=collections.Counter(i['province'] for i in ids.values())
print('rows',len(atlas),'groups',len(ids),'mapped',len(ids)-regions[None],'unknown',regions[None],'provinces',len(set(regions)-{None}))
