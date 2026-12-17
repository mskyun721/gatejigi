import tomllib

from gatejigi.hosts.base import HostSpec, Permissions


def skips_approval(text: str) -> bool:
    try:
        return tomllib.loads(text).get("approval_policy") == "never"
    except tomllib.TOMLDecodeError:
        return False


SPEC = HostSpec(
    name="codex",
    executable="codex",
    skills_dir=".agents/skills",
    verified=True,
    guard_note="guard hook 지원 여부 미확인: 승인 모드·sandbox 설정에 의존",
    permissions=Permissions(
        project_files=(".codex/config.toml",),
        user_files=(".codex/config.toml",),
        skips_approval=skips_approval,
    ),
)
