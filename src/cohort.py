"""Build the public search projection without the source message."""
import json
from pathlib import Path

CATALOG = json.loads((Path(__file__).resolve().parents[1] / 'assets/catalog.json').read_text())
BY_NAME = {key.casefold(): entry['name'] for entry in CATALOG for key in [entry['name'], *entry['aliases']]}


def prepare(item):
    from eligibility import enrich
    flags = enrich(item, CATALOG)
    canonical = lambda values: {BY_NAME.get(p.casefold(), p) for p in values}
    excluded = canonical(item['excludedPrograms'] + flags['excludedPrograms'])
    programs = canonical(item['programs'] +
                         flags['preferredPrograms'] + flags['requiredPrograms']) - excluded
    item.update(flags)
    item['excludedPrograms'] = sorted(excluded)
    item['programs'] = sorted(programs)
    for key in ('preferredPrograms','requiredPrograms','mentionedPrograms'):
        item[key] = sorted(canonical(item[key]) - excluded)
    item['hasPoster'] = bool(item.get('posterFacts'))
    terms = [item.get(k) or '' for k in ('title','location','province','theme','region')]
    terms += item['roles'] + item['clusters'] + item['programs'] + item['topics']
    terms.extend(a for x in CATALOG if x['name'] in programs for a in x['aliases'])
    item['search'] = ' '.join(dict.fromkeys(' '.join(terms).casefold().split()))
