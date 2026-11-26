"""Regenera o manifest de geração (ons_geracao_usina_2_manifest.json) com sha256/bytes
para todos os arquivos mensais presentes em data/raw/ons/geracao_usina_2/."""
import hashlib, json, re
from pathlib import Path
from datetime import datetime, timezone

RAW = Path("data/raw/ons/geracao_usina_2")
META = Path("data/metadata")
PATTERN = re.compile(r"GERACAO_USINA-2_(\d{4})_(\d{2})\.parquet")
BUCKET = "https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/geracao_usina_2_ho/"

def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024*1024), b""):
            h.update(block)
    return h.hexdigest()

files = sorted(RAW.glob("GERACAO_USINA-2_*.parquet"))
entries = []
for p in files:
    m = PATTERN.match(p.name)
    if not m:
        continue
    entries.append({
        "file": p.name,
        "bytes": p.stat().st_size,
        "sha256": sha256(p),
        "source_url": BUCKET + p.name,
    })
entries.sort(key=lambda e: e["file"])

manifest = {
    "source": "ONS Dados Abertos, Geração por Usina em Base Horária",
    "dataset_url": "https://dados.ons.org.br/dataset/geracao-usina-2",
    "resource_api": "https://dados.ons.org.br/api/3/action/package_show?id=geracao-usina-2",
    "license_note": "The dataset page specifies CC-BY attribution; credit ONS and identify transformations when redistributing.",
    "retrieval_scope": f"{entries[0]['file'][12:16]}-{entries[0]['file'][17:19]} through {entries[-1]['file'][12:16]}-{entries[-1]['file'][17:19]} monthly Parquet files",
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "files": entries,
}
(META / "ons_geracao_usina_2_manifest.json").write_text(
    json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"manifest regenerated: {len(entries)} files")
for e in entries[:3]:
    print(e["file"], e["bytes"])
print("...")
for e in entries[-3:]:
    print(e["file"], e["bytes"])
