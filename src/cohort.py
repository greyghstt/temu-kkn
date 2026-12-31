"""Build the public search projection without the source message."""
import json
from pathlib import Path

CATALOG = json.loads((Path(__file__).resolve().parents[1] / 'assets/catalog.json').read_text())
BY_NAME = {key.casefold(): entry['name'] for entry in CATALOG for key in [entry['name'], *entry['aliases']]}


def prepare(item):
    from eligibility import enrich, exclusion_supported
    flags = enrich(item, CATALOG)

    def canonical(values):
        result = set()
        for value in values or []:
            if not value:
                continue
            text = str(value)
            result.add(BY_NAME.get(text.casefold(), text))
        return result

    existing_excluded = canonical(item.get('excludedPrograms'))
    existing_required = canonical(item.get('requiredPrograms'))
    existing_preferred = canonical(item.get('preferredPrograms'))
    existing_mentioned = canonical(item.get('mentionedPrograms'))
    existing_programs = canonical(item.get('programs'))
    existing_all = bool(item.get('allPrograms'))
    existing_clusters = set(item.get('mentionedClusters') or [])

    # Legacy arrays have no source proof. When source text exists, only
    # verified structured exclusions may affect filtering and public output.
    has_raw_evidence = bool(item.get('body') or item.get('text') or item.get('guideFacts') or item.get('posterFacts'))
    excluded = canonical(flags['excludedPrograms']) | (set() if has_raw_evidence else existing_excluded)
    preferred = (existing_preferred | canonical(flags['preferredPrograms'])) - excluded
    required = (
        existing_required | canonical(flags['requiredPrograms'])
    ) - excluded - preferred
    # Legacy ``programs`` may contain mere mentions or composition text; keep
    # them visible as mentions but never promote them to eligible programs.
    mentioned = (
        existing_mentioned
        | canonical(flags['mentionedPrograms'])
        | existing_programs
    ) - excluded
    programs = required | preferred
    # Structured eligibility rules from raw sources are authoritative; legacy
    # broad flags may have matched scoped phrases such as "Soshum — semua prodi".
    all_programs = (
        bool(flags['allPrograms'])
        if has_raw_evidence
        else existing_all or bool(flags['allPrograms'])
    )

    item.update(flags)
    item['excludedPrograms'] = sorted(excluded)
    item['preferredPrograms'] = sorted(preferred)
    item['requiredPrograms'] = sorted(required)
    item['mentionedPrograms'] = sorted(mentioned)
    item['programs'] = sorted(programs)
    item['allPrograms'] = all_programs
    item['mentionedClusters'] = sorted(
        existing_clusters | set(flags.get('mentionedClusters') or [])
    )
    semantic = item.get("semanticProfile")
    if semantic and semantic.get("eligibility"):
        rules = []
        seen = set()
        for f in semantic["eligibility"]:
            if f["rule"] == "excluded" and not exclusion_supported(f["quote"], f["scope"], f["target"], CATALOG):
                continue
            key = (f["scope"], f["target"], f["rule"])
            if key in seen: continue
            seen.add(key)
            rules.append(dict(scope=f["scope"],target=f["target"],rule=f["rule"],order=None,
                evidence={"quote":f["quote"],"source":"announcement" if f["ref"].startswith("post:") else "guide","topic":"Prodi","page":None}))
        # A partial model response cannot remove direct exclusions from the
        # current announcement or restore an explicitly excluded target.
        # Also retain direct open-all evidence when the model omits it.
        direct=[r for r in flags["eligibilityRules"] if r.get("evidence",{}).get("source")=="announcement" and r.get("rule") in ("excluded","all") and r.get("scope") in ("program","faculty","cluster")]
        direct_excluded={(r["scope"],r["target"]) for r in direct if r["rule"]=="excluded"}
        rules=[r for r in rules if (r["scope"],r["target"]) not in direct_excluded or r["rule"]=="excluded"]
        seen={(r["scope"],r["target"],r["rule"]) for r in rules}
        for r in direct:
            key=(r["scope"],r["target"],r["rule"])
            if key not in seen:rules.append(r);seen.add(key)
        # The AI academic profile only has program/faculty/cluster scopes;
        # do not discard explicitly requested divisions from the original.
        rules.extend(r for r in flags["eligibilityRules"] if r.get("scope") == "division")
        item["eligibilityRules"] = rules
        item["allPrograms"] = any(r["scope"]=="program" and r["target"] is None and r["rule"]=="all" for r in rules)
        if item["allPrograms"]:
            for r in rules:
                if r["scope"]=="program" and r["rule"]=="required":r["rule"]="mentioned"
        for key, rule in (("requiredPrograms","required"),("preferredPrograms","preferred"),("excludedPrograms","excluded"),("mentionedPrograms","mentioned")):
            item[key]=sorted({r["target"] for r in rules if r["scope"]=="program" and r["rule"]==rule and r["target"]})
        item["programs"]=sorted(set(item["requiredPrograms"]+item["preferredPrograms"])-set(item["excludedPrograms"]))
        item["mentionedClusters"]=sorted({r["target"] for r in rules if r["scope"]=="cluster" and r["target"]})
        programs=set(item["programs"])
    # Include explicit openings in the division filter, not just roles guessed
    # from the broader profile.
    item["roles"] = sorted(set(item.get("roles") or []) | {
        r["target"] for r in item.get("eligibilityRules", [])
        if r.get("scope") == "division" and r.get("rule") in ("required", "preferred") and r.get("target")
    })
    item['hasPoster'] = bool(item.get('posterFacts'))
    terms = [item.get(k) or '' for k in ('title','location','province','theme','region')]
    terms += list(item.get('roles') or []) + list(item.get('clusters') or [])
    terms += item['programs'] + list(item.get('topics') or [])
    terms.extend(a for x in CATALOG if x['name'] in programs for a in x['aliases'])
    item['search'] = ' '.join(dict.fromkeys(' '.join(terms).casefold().split()))
