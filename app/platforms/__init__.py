from .github import GitHubPlatform
from .gitlab import GitLabPlatform
from .bitbucket import BitbucketPlatform

PLATFORMS = {
    "github": GitHubPlatform,
    "gitlab": GitLabPlatform,
    "bitbucket": BitbucketPlatform,
}
