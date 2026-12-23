#!/usr/bin/env bash
# Проверка ontology/civ6.owl библиотеками Protégé без интерфейса: ризонер HermiT, профиль OWL 2 DL, запросы DL Query.
# Нужны: Java 11+ (javac), unzip, распакованный Protégé 5.6.9 в корне проекта (Protege-5.6.9/).
# Запуск из корня проекта:  bash scripts/protege-check/run.sh
set -euo pipefail
export MSYS_NO_PATHCONV=1

SEP=":"; PWD_FLAG=""
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) SEP=";"; PWD_FLAG="-W";; esac  # Windows: пути вида C:/...
ROOT="$(cd "$(dirname "$0")/../.." && pwd $PWD_FLAG)"
P="$ROOT/Protege-5.6.9"
CACHE="$ROOT/.cache/protege-check"
[ -d "$P" ] || { echo "Нет $P — распакуйте Protégé 5.6.9 в корень проекта"; exit 1; }

# Внутри Protégé библиотеки вложены в jar-файлы плагинов — достаём их один раз
if [ ! -d "$CACHE/lib" ]; then
  mkdir -p "$CACHE/lib"
  unzip -oq -j "$P/bundles/owlapi-osgidistribution.jar" 'lib/*.jar' -d "$CACHE/lib"
  unzip -oq -j "$P/plugins/org.semanticweb.hermit-1.4.3.456.jar" '*.jar' -d "$CACHE/lib"
fi

CP="$P/bundles/*${SEP}$CACHE/lib/*${SEP}$P/plugins/org.semanticweb.hermit-1.4.3.456.jar"

mkdir -p "$CACHE/classes"
javac -nowarn -encoding UTF-8 -cp "$CP" -d "$CACHE/classes" "$ROOT/scripts/protege-check/ProtegeCheck.java"
java -Dfile.encoding=UTF-8 -Dstdout.encoding=UTF-8 -cp "$CACHE/classes${SEP}$CP" ProtegeCheck "$ROOT" 2>&1 \
  | grep -vE "DEBUG|INFO|WARN|^\s+at |SLF4J|ServiceConfigurationError|Failed to instantiate"
