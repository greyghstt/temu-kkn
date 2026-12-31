import pathlib, re, json, unicodedata, sys, html
from urllib.parse import unquote

root = pathlib.Path(sys.argv[1]).resolve()
files = list(root.rglob("*.html")) + list(root.rglob("*.json")) + list(root.rglob("*.ics"))

# Public narahubung contacts are intentionally published as WhatsApp buttons.
# Every other phone/email/WA occurrence must remain redacted.
allowed_numbers = set()
allowed_urls = set()
data_path = root / "data.json"
if data_path.is_file():
    data = json.loads(data_path.read_text())
    for item in data.get("items", []):
        contacts = item.get("contacts") or []
        if not isinstance(contacts, list):
            raise SystemExit("invalid contacts payload")
        seen = set()
        for contact in contacts:
            if not isinstance(contact, dict):
                raise SystemExit("invalid contact entry")
            wa = contact.get("wa")
            if not isinstance(wa, str) or not re.fullmatch(r"628[1-9]\d{7,10}", wa):
                raise SystemExit("invalid contact WhatsApp number")
            if wa in seen:
                raise SystemExit("duplicate contact WhatsApp number")
            if set(contact) != {"role", "wa"} or "name" in contact:
                raise SystemExit("invalid public contact fields")
            role = contact.get("role")
            if role is not None and not re.fullmatch(
                r"(?:Saintek|Agro|Medika|Soshum|Umum|Agrokompleks)"
                r"(?: & (?:Saintek|Agro|Medika|Soshum|Umum|Agrokompleks))*",
                role,
            ):
                raise SystemExit("invalid contact role")
            seen.add(wa)
            allowed_numbers.add(wa)
            allowed_urls.add("https://wa.me/" + wa)
        if len(seen) > 6:
            raise SystemExit("too many contacts for one team")

rules = {
    "phone": r"(?<![a-zA-Z0-9])(\+?62|0)8[1-9]([ .()\-]*[0-9]){7,11}(?!\d)",
    "email": r"[\w.+-]+@[\w-]+\.[A-Za-z]+",
    "wa": r"https?://(?:wa\.me/|api\.whatsapp\.com/send/??\?phone=)\+?\d{7,}",
    "private": r"/home/[^/]+|/private/|TELEGRAM_BOT_TOKEN|\.sqlite\b|source_key|auth_token|/ops-staging/",
}
err = {}
print("Release", root)

for key in ("phone", "email", "wa", "private"):
    pattern = re.compile(rules[key], re.I)
    bad_files = []
    hits = 0
    for path in files:
        source = unicodedata.normalize("NFKC", unquote(html.unescape(path.read_text())))
        if key in ("phone", "wa"):
            # Allowed CP numbers may appear only as structured WhatsApp href targets
            # in HTML or as the exact wa field in data.json, never in visible text.
            if path.suffix == ".html":
                for url in allowed_urls:
                    source = source.replace(f'href="{url}"', "")
            elif path.name == "data.json":
                for wa in allowed_numbers:
                    source = source.replace(f'"wa":"{wa}"', "")
        leaked = False
        for match in pattern.finditer(source):
            hits += 1
            leaked = True
        if leaked:
            bad_files.append(str(path.relative_to(root)))
    rel = bad_files[:3]
    if key == "wa":
        print(f"{key} {hits} {rel} (allowed CP links {len(allowed_urls)})")
    else:
        print(f"{key} {hits} {rel}")
    if hits:
        err[key] = hits
print(f"cp_contacts {len(allowed_numbers)}")
sys.exit(bool(err))
