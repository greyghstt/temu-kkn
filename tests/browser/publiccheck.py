import pathlib, re, json, unicodedata, sys, html
from urllib.parse import unquote

root = pathlib.Path(sys.argv[1]).resolve()
files = list(root.rglob("*.html")) + list(root.rglob("*.json")) + list(root.rglob("*.ics"))
rules = {
    "phone": r"(?<![a-zA-Z0-9])(\+?62|0)8[1-9]([ .()\-]*[0-9]){7,11}(?!\d)",
    "email": r"[\w.+-]+@[\w-]+\.[A-Za-z]+",
    "wa": r"https?://(?:wa.me/|api.whatsapp.com/send/??\?phone=)\+?\d{7,}",
    "private": r"/home/[^/]+|/private/|TELEGRAM_BOT_TOKEN|\.sqlite\b|source_key|auth_token|/ops-staging/",
}
err = {}
print("Release", root)
for k, r in rules.items():
    pat = re.compile(r, re.I)
    count = []
    for f in files:
        src = unicodedata.normalize("NFKC", unquote(html.unescape(f.read_text())))
        if pat.search(src):
            count.append(str(f.relative_to(root)))
    print(k, len(count), count[:3])
    if count:
        err[k] = len(count)
sys.exit(bool(err))
