set -eu
here="$(cd "$(dirname "$0")" && pwd)"
save() {
  python3 tools/list_functions.py
  git add -A
  git -c user.name=dev -c user.email=dev@example.invalid commit -qm "$1"
}
git init -q -b main .
printf '__pycache__/\n' > .gitignore
cp -R "$here/files/base/." .
save "주문 합계"
git checkout -q -b feat/gift-wrap
cp -R "$here/files/ours/." .
save "선물 포장비와 포장 매출 집계 추가"
git checkout -q main
cp -R "$here/files/theirs/." .
save "회원 할인 추가, price_of 를 line_price 로 변경"
git checkout -q feat/gift-wrap
git -c user.name=dev -c user.email=dev@example.invalid merge -q main > /dev/null 2>&1 || true
git config user.name dev
git config user.email dev@example.invalid
