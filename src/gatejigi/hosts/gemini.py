from gatejigi.hosts.base import HostSpec

SPEC = HostSpec(
    name="gemini",
    executable="gemini",
    skills_dir=".gemini/skills",
    verified=False,
    guard_note="guard hook 미지원: 승인 모드·sandbox 설정에 의존",
)
