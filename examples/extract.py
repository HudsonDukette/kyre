# The same JSONL extractor in Python, for the speed comparison.
import json
import sys

args = sys.argv[1:]
if not args:
    print("use: python3 examples/extract.py FILE.jsonl")
else:
    out = []
    with open(args[0]) as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            prompt = "Answer in one sentence. Question: " + str(rec["text"])
            out.append(json.dumps({"id": rec["id"], "len": len(prompt), "prompt": prompt},
                                  separators=(",", ":")))
    sys.stdout.write("\n".join(out))
    if out:
        sys.stdout.write("\n")
