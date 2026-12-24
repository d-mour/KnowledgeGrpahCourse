"""Проверяет версию Java, выбранной для экспорта."""

import os
import re
import subprocess
import sys


def main(java):
    try:
        result = subprocess.run(
            [java, '-XshowSettings:properties', '-version'],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
    except OSError as exc:
        print(f'ERROR: Cannot run Java: {exc}', file=sys.stderr)
        return 2

    match = re.search(
        rb'^\s*java\.specification\.version\s*=\s*(\d+(?:\.\d+)*)\s*$', result.stdout, re.MULTILINE
    )
    if result.returncode or not match:
        print(f'ERROR: Cannot determine the Java version from "{java}".', file=sys.stderr)
        return 2
    version = match[1].decode('ascii')
    if int(version.split('.')[0]) < 24:
        print(f'ERROR: Java 24+ is required; "{java}" reports {version}.', file=sys.stderr)
        return 2
    print(f'Java {version}: {java}')
    return 0


if __name__ == '__main__':
    sys.exit(main(os.environ['JAVA_EXE']))
