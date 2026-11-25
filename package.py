#!/usr/bin/env python3
"""Skill'i claude.ai'ye yüklenecek zip olarak paketle.

Zip kökünde skill klasörü olur (turkiye-bom-tedarik/SKILL.md ...). Testler, fixture'lar ve
evals pakete girmez (yalnızca geliştirme içindir).

Kullanım:  python package.py            -> turkiye-bom-tedarik.zip (kurulum için install.py'yi kullan)
Claude Code için paketlemeye gerek yok: klasörü ~/.claude/skills/ altına kopyala veya bağla.
"""
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKILL = ROOT / "turkiye-bom-tedarik"
EXCLUDE_DIRS = {"tests", "evals", "__pycache__", ".pytest_cache", "work"}
ALLOWED_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}


def check_frontmatter():
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        sys.exit("SKILL.md frontmatter bulunamadı")
    keys = {ln.split(":", 1)[0] for ln in m.group(1).splitlines() if ln and not ln.startswith(" ")}
    extra = keys - ALLOWED_KEYS
    if extra:
        sys.exit(f"claude.ai bu frontmatter alanlarını kabul etmiyor: {sorted(extra)}")
    name = re.search(r"^name:\s*(\S+)", m.group(1), re.M).group(1)
    desc = re.search(r"^description:\s*(.+)$", m.group(1), re.M).group(1)
    if name != SKILL.name:
        sys.exit(f"name '{name}' klasör adıyla ('{SKILL.name}') aynı olmalı")
    if len(desc) > 1024:
        sys.exit(f"description {len(desc)} karakter (sınır 1024)")
    body_lines = text[m.end():].count("\n")
    if body_lines > 500:
        sys.exit(f"SKILL.md gövdesi {body_lines} satır (önerilen < 500)")


def build(out=None):
    out = Path(out or ROOT / f"{SKILL.name}.zip")
    out.parent.mkdir(exist_ok=True)
    n = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(SKILL.rglob("*")):
            rel = p.relative_to(SKILL)
            if p.is_dir() or EXCLUDE_DIRS & set(rel.parts) or p.suffix == ".pyc":
                continue
            z.write(p, f"{SKILL.name}/{rel.as_posix()}")
            n += 1
    print(f"OK: {n} dosya -> {out} ({out.stat().st_size // 1024} KB)")
    return out


def main():
    check_frontmatter()
    build()


if __name__ == "__main__":
    main()
