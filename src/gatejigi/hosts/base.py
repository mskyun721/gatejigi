from dataclasses import dataclass


@dataclass(frozen=True)
class HostSpec:
    name: str
    executable: str
    skills_dir: str  # project-scope skills location, posix path relative to the project root
    verified: bool  # True once the location was confirmed against the real CLI
