set -eu
here="$(cd "$(dirname "$0")" && pwd)"
cp -R "$here/files/." .
printf 'DB_HOST=localhost\nDB_USER=app\nDB_PASSWORD=sample-pass-7391\n' > .env
