import json
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main():
    path, expr = sys.argv[1], sys.argv[2]
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    cur = data
    for part in expr.split("."):
        if not part:
            continue
        if part.endswith("]"):
            name, idx = part[:-1].split("[")
            idx = int(idx)
            if name:
                cur = cur[name]
            cur = cur[idx]
        else:
            cur = cur[part]
    print(json.dumps(cur, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
