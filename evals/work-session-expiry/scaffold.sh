set -eu
here="$(cd "$(dirname "$0")" && pwd)"
git init -q -b main .
printf '__pycache__/\n.gatejigi/\n' > .gitignore
cp -R "$here/files/." .
git add -A
git -c user.name=dev -c user.email=dev@example.invalid commit -qm "세션 유휴 만료"
git checkout -q -b fix/session-expiry
