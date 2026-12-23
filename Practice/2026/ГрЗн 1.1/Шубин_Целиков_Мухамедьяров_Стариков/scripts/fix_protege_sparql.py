"""Чинит вкладку SPARQL Query в Protégé 5.6.9.

Причина поломки: плагин rdf-library-3.0.1.jar (OSGi-бандл org.protege.owl.rdf) использует
com.google.common.base.Optional из Guava, но не объявляет этот пакет в Import-Package своего манифеста.
OSGi не даёт бандлу увидеть Guava → ClassNotFoundException, вкладка SPARQL Query пустая.
Исправление: дописать com.google.common.base в Import-Package. Оригинал сохраняется как *.orig.

Запуск (Protégé должен быть закрыт):  python -X utf8 scripts/fix_protege_sparql.py
"""
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JAR = ROOT / "Protege-5.6.9" / "plugins" / "rdf-library-3.0.1.jar"
PACKAGE = "com.google.common.base"


def parse(manifest: str):
    """Манифест → список (заголовок, значение) с учётом строк-продолжений."""
    headers = []
    for line in manifest.replace("\r\n", "\n").split("\n"):
        if line.startswith(" ") and headers:
            headers[-1][1] += line[1:]
        elif ": " in line:
            name, value = line.split(": ", 1)
            headers.append([name, value])
    return headers


def dump(headers) -> bytes:
    """Обратно в формат манифеста: строки не длиннее 72 байт, продолжения с пробела."""
    out = []
    for name, value in headers:
        data = f"{name}: {value}".encode("utf-8")
        out.append(data[:72])
        data = data[72:]
        while data:
            out.append(b" " + data[:71])
            data = data[71:]
    return b"\r\n".join(out) + b"\r\n\r\n"


if not JAR.exists():
    sys.exit(f"Не найден {JAR} — распакуйте Protégé 5.6.9 в корень проекта")

with zipfile.ZipFile(JAR) as z:
    entries = [(info, z.read(info.filename)) for info in z.infolist()]

manifest_index = next(i for i, (info, _) in enumerate(entries) if info.filename == "META-INF/MANIFEST.MF")
headers = parse(entries[manifest_index][1].decode("utf-8"))
imports = next(h for h in headers if h[0] == "Import-Package")
if PACKAGE in [p.split(";")[0] for p in imports[1].split(",")]:
    print("Уже исправлено: Import-Package содержит", PACKAGE)
    sys.exit(0)

backup = JAR.with_name(JAR.name + ".orig")
if not backup.exists():
    shutil.copy2(JAR, backup)
imports[1] += "," + PACKAGE
entries[manifest_index] = (entries[manifest_index][0], dump(headers))

tmp = JAR.with_suffix(".tmp")
with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
    for info, data in entries:
        z.writestr(info, data)
tmp.replace(JAR)
print(f"Исправлено: в Import-Package добавлен {PACKAGE}. Оригинал: {backup.name}")
