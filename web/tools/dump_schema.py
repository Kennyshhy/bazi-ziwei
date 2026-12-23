import json
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def walk(obj, depth=0, max_depth=4, name="root"):
    pad = "  " * depth
    if isinstance(obj, dict):
        print(f"{pad}{name}: dict[{len(obj)}]")
        if depth >= max_depth:
            return
        for k, v in obj.items():
            walk(v, depth + 1, max_depth, k)
    elif isinstance(obj, list):
        sample = json.dumps(obj[0], ensure_ascii=False)[:160] if obj else ""
        print(f"{pad}{name}: list[{len(obj)}] first={sample}")
        if obj and isinstance(obj[0], (dict, list)) and depth < max_depth:
            walk(obj[0], depth + 1, max_depth, name + "[]")
    else:
        s = json.dumps(obj, ensure_ascii=False)
        if len(s) > 140:
            s = s[:140] + "…"
        print(f"{pad}{name}: {type(obj).__name__} = {s}")


if __name__ == "__main__":
    path = sys.argv[1]
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    walk(data)
