from gatejigi.hosts.base import HostSpec

SPEC = HostSpec(
    name="codex",
    executable="codex",
    skills_dir=".agents/skills",
    verified=True,
    guard_note="guard hook 지원 여부 미확인: 승인 모드·sandbox 설정에 의존",
)
