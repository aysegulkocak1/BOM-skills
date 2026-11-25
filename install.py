#!/usr/bin/env python3
"""Skill'i tek komutla kur / güncelle.

  python install.py

1. Claude Code: skill'i ~/.claude/skills/turkiye-bom-tedarik/ altına kopyalar (eski sürümün üstüne yazar).
2. claude.ai: yüklenecek zip'i üretir ve bu klasörün köküne koyar: turkiye-bom-tedarik.zip
   (claude.ai -> Ayarlar -> Yetenekler (Capabilities) -> Skills -> Yükle; ayrıntı README.md)

Seçenekler:  --only-zip   yalnızca zip üret      --only-code   yalnızca Claude Code'a kur
Skill'i değiştirdikten sonra bu komutu yeniden çalıştırman yeterli.
"""
import shutil
import sys
from pathlib import Path

import package  # aynı klasördeki package.py: frontmatter kontrolü + zip

ROOT = Path(__file__).resolve().parent
SKILL = ROOT / "turkiye-bom-tedarik"
DEV_ONLY = shutil.ignore_patterns("tests", "evals", "__pycache__", ".pytest_cache", "work", "*.pyc")


def install_claude_code():
    dest = Path.home() / ".claude" / "skills" / SKILL.name
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(SKILL, dest, ignore=DEV_ONLY)
    print(f"[Claude Code] kuruldu: {dest}")
    print("              Açık bir Claude Code oturumu varsa /reload-skills yaz (veya oturumu yeniden başlat).")


def build_zip():
    package.check_frontmatter()
    zip_path = package.build(ROOT / f"{SKILL.name}.zip")
    print(f"[claude.ai]   zip hazır: {zip_path}")
    print("              claude.ai -> Ayarlar -> Yetenekler -> Skills -> 'Skill yükle' -> bu zip'i seç.")
    print("              Güncellerken önce eski skill'i silip yenisini yükle.")


if __name__ == "__main__":
    args = set(sys.argv[1:])
    if "-h" in args or "--help" in args:
        print(__doc__)
        sys.exit(0)
    if "--only-zip" not in args:
        install_claude_code()
    if "--only-code" not in args:
        build_zip()
