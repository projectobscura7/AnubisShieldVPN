"""Generate a text-based ER diagram from SQLAlchemy models for docs/DB_SCHEMA.md"""
import sys
sys.path.insert(0, r"C:\Users\KAMI's PC\AnubisShieldVPN\backend\api")

# Parse db_models.py manually to extract table/column info
import ast, re

with open(r"C:\Users\KAMI's PC\AnubisShieldVPN\backend\api\app\db_models.py", encoding="utf-8") as f:
    source = f.read()

# Extract class definitions and their mapped columns
tables = {}
current_class = None
for line in source.splitlines():
    cls_match = re.match(r"^class (\w+)\(Base\)", line)
    if cls_match:
        current_class = cls_match.group(1)
        tables[current_class] = {"columns": [], "fks": []}
        continue
    if current_class:
        col_match = re.match(r"\s+(\w+):\s+Mapped\[(.+?)\]\s*=\s*mapped_column\((.+)\)", line)
        if col_match:
            col_name = col_match.group(1)
            col_type = col_match.group(2)
            col_def = col_match.group(3)
            fk = re.search(r'ForeignKey\("([^"]+)"\)', col_def)
            pk = "primary_key=True" in col_def or "PRIMARY KEY" in col_def
            null = "nullable=True" in col_def
            tables[current_class]["columns"].append({
                "name": col_name,
                "type": col_type.replace("str | None", "str?").replace("datetime | None", "datetime?"),
                "pk": pk,
                "fk": fk.group(1) if fk else None,
                "nullable": null,
            })
            if fk:
                tables[current_class]["fks"].append((col_name, fk.group(1)))

output = ["# AnubisShield VPN — Database Schema\n"]
output.append("Generated from `backend/api/app/db_models.py`\n")
output.append("---\n")

for table, info in tables.items():
    output.append(f"## `{table}`\n")
    output.append("| Column | Type | PK | Nullable | FK |")
    output.append("|--------|------|----|---------|----|")
    for col in info["columns"]:
        pk_mark = "PK" if col["pk"] else ""
        null_mark = "YES" if col["nullable"] else "NO"
        fk_mark = col["fk"] if col["fk"] else ""
        output.append(f"| `{col['name']}` | `{col['type']}` | {pk_mark} | {null_mark} | {fk_mark} |")
    output.append("")

print("\n".join(output))
