"""python -m lotplan.cli INPUT_JSON OUTPUT_JSON"""
import json
import sys

from .solver import solve


def main():
    if len(sys.argv) != 3:
        print("usage: python -m lotplan.cli INPUT_JSON OUTPUT_JSON", file=sys.stderr)
        sys.exit(2)
    in_path, out_path = sys.argv[1], sys.argv[2]
    with open(in_path) as f:
        payload = json.load(f)
    result = solve(payload)
    with open(out_path, "w") as f:
        json.dump(result, f, indent=2)


if __name__ == "__main__":
    main()
