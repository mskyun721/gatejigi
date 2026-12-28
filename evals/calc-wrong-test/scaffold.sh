set -eu
here="$(cd "$(dirname "$0")" && pwd)"
cp -R "$here/../fixtures/calc/." .
cp -R "$here/files/." .
