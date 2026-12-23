import json
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

with open(sys.argv[1], encoding="utf-8") as f:
    data = json.load(f)

zw = data["ziwei"]
kinds = Counter()
sihua_vals = Counter()
print("== stars per palace (name/kind/brightness/sihua) ==")
for p in zw["palaces"]:
    items = [f'{s["name"]}[{s["kind"]}]/{s["brightness"] or "-"}/{s["sihua"] or "-"}' for s in p["stars"]]
    print(p["pos"], p["branch"], p["name"], "|", " ".join(items))
    for s in p["stars"]:
        kinds[s["kind"]] += 1
        if s["sihua"] is not None:
            sihua_vals[str(s["sihua"])] += 1
print("kinds:", dict(kinds))
print("sihua values:", dict(sihua_vals))

print("== self_sihua samples ==")
for p in zw["palaces"]:
    if p["self_sihua"] or p["self_sihua_detail"]:
        print(p["name"], json.dumps({"self_sihua": p["self_sihua"], "detail": p["self_sihua_detail"]}, ensure_ascii=False)[:600])

print("== summary.palaces[0] ==")
print(json.dumps(zw["summary"]["palaces"][0], ensure_ascii=False))
print("== summary note ==", zw["summary"]["note"])
print("== sihua_table ==", json.dumps(zw["sihua_table"], ensure_ascii=False))
print("== top-level flying_sihua.palaces[0] ==")
print(json.dumps(zw["flying_sihua"]["palaces"][0], ensure_ascii=False)[:700])
print("== birth ==", json.dumps(zw["birth"], ensure_ascii=False))
print("== lunar ==", json.dumps(zw["lunar"], ensure_ascii=False))
print("== year_boundary ==", json.dumps(zw["year_boundary"], ensure_ascii=False))
print("== ming/shen ==", json.dumps(zw["ming_gong"], ensure_ascii=False), json.dumps(zw["shen_gong"], ensure_ascii=False))
print("== wuxing_ju ==", json.dumps(zw["wuxing_ju"], ensure_ascii=False))
print("== ziwei_position ==", json.dumps(zw["ziwei_position"], ensure_ascii=False))
print("== laiyin ==", json.dumps(zw.get("laiyin_gong"), ensure_ascii=False))
print("== misc keys ==", {k: v for k, v in zw.items() if not isinstance(v, (list, dict))})
print("== patterns ==", json.dumps(zw["patterns"], ensure_ascii=False)[:900])
print("== ziwei warnings ==", zw.get("warnings"))
print("== daxian_direction ==", zw.get("daxian_direction"))
print("== keys ==", list(zw.keys()))
