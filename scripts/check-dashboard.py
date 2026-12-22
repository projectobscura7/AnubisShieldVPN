import json

with open(r"C:\Users\KAMI's PC\AnubisShieldVPN\infra\monitoring\grafana-dashboard-production.json", encoding="utf-8") as f:
    d = json.load(f)

panels = d.get("panels", [])
print(f"Total panels: {len(panels)}")
for p in panels:
    ptype = p.get("type", "?")
    ptitle = p.get("title", "untitled")
    print(f"  [{ptype}] {ptitle}")
    if p.get("panels"):
        for sub in p["panels"]:
            stype = sub.get("type", "?")
            stitle = sub.get("title", "untitled")
            print(f"    [{stype}] {stitle}")
