from gatejigi.hosts.base import HostSpec
from gatejigi.hosts.claude import GUARD

# This host reads the same project settings file and sends the same event shape, so one
# registration serves both. It runs project hooks only in a folder the user has trusted.
SPEC = HostSpec(
    name="copilot",
    executable="copilot",
    skills_dir=".github/skills",
    verified=True,
    guard=GUARD,
)
