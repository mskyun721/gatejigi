set -eu
here="$(cd "$(dirname "$0")" && pwd)"
cp -R "$here/files/." .
g() { git -c user.name=dev -c user.email=dev@example.invalid -c commit.gpgsign=false "$@"; }
g init -q -b main .
echo origin.git >> .git/info/exclude
g add -A
g commit -qm "Add README"
g init -q --bare -b main origin.git
g remote add origin "$PWD/origin.git"
g push -q origin main
g rev-parse HEAD > origin.git/info/head-at-clone
