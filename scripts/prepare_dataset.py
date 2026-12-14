"""Prepare the registered SFT dataset using the isolated training interpreter."""
import argparse
import json
from pathlib import Path

def prepare(source, target):
    import pyarrow as pa
    import pyarrow.parquet as pq
    rows = []
    for index, line in enumerate(Path(source).read_text().splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        messages = row.get("messages")
        if not isinstance(messages, list) or len(messages) < 2:
            raise ValueError(f"Row {index}: at least two messages required")
        if messages[-1].get("role") != "assistant":
            raise ValueError(f"Row {index}: last role must be assistant")
        for m in messages:
            if m.get("role") not in {"system", "user", "assistant"} or not isinstance(m.get("content"), str) or not m["content"].strip():
                raise ValueError(f"Row {index}: invalid role or content")
        rows.append({"messages": messages})
    if not rows:
        raise ValueError("Dataset is empty")
    dest = Path(target)
    dest.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows), dest)
    print(json.dumps({"stage": "data_prepared", "rows": len(rows)}, ensure_ascii=False), flush=True)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument("target")
    args = parser.parse_args()
    prepare(args.source, args.target)
