from pydantic import BaseModel, Field, HttpUrl

class ProviderCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    base_url: str = Field(min_length=8, max_length=500)
    api_key: str = Field(min_length=1, max_length=500)

class ProviderUsagePolicyUpdate(BaseModel):
    daily_request_limit: int = Field(default=0, ge=0, le=10000)

class TaskCreate(BaseModel):
    prompt: str = Field(min_length=2, max_length=12000)
    category: str | None = None


class CouncilCreate(BaseModel):
    goal: str = Field(min_length=10, max_length=8000)
    max_agents: int = Field(default=3, ge=2, le=4)
    project: str = Field(default="default", pattern="^[a-z0-9][a-z0-9_-]{0,39}$")


class WorkflowCreate(BaseModel):
    goal: str = Field(min_length=10, max_length=8000)
    max_steps: int = Field(default=4, ge=2, le=5)
    project: str = Field(default="default", pattern="^[a-z0-9][a-z0-9_-]{0,39}$")


class AgentToolChatCreate(BaseModel):
    prompt: str = Field(min_length=2, max_length=8000)
    max_tool_calls: int = Field(default=3, ge=1, le=4)


class ToolRequestCreate(BaseModel):
    tool: str = Field(pattern="^(workspace_list|workspace_read|workspace_write)$")
    path: str = Field(min_length=1, max_length=240)
    content: str | None = Field(default=None, max_length=20000)


class RepairProposalCreate(BaseModel):
    path: str = Field(min_length=1, max_length=240)
    content: str = Field(min_length=1, max_length=20000)
    summary: str = Field(min_length=3, max_length=500)


class ResearchFetchCreate(BaseModel):
    url: str = Field(min_length=9, max_length=2048)
    project: str = Field(default="default", pattern="^[a-z0-9][a-z0-9_-]{0,39}$")
    published_at: str | None = Field(default=None, max_length=40)


class ResearchAnalyzeCreate(BaseModel):
    goal: str = Field(min_length=10, max_length=4000)
    source_ids: list[str] = Field(min_length=1, max_length=5)
    project: str = Field(default="default", pattern="^[a-z0-9][a-z0-9_-]{0,39}$")


class ResearchClaimReviewCreate(BaseModel):
    verdict: str = Field(pattern="^(confirmed|disputed|unverified)$")
    note: str | None = Field(default=None, max_length=500)


class MemoryCreate(BaseModel):
    project: str = Field(default="default", pattern="^[a-z0-9][a-z0-9_-]{0,39}$")
    kind: str = Field(default="note", pattern="^(note|preference|decision|lesson|research)$")
    title: str = Field(min_length=2, max_length=160)
    content: str = Field(min_length=2, max_length=8000)
    tags: list[str] = Field(default_factory=list, max_length=10)
    source_ref: str | None = Field(default=None, max_length=120)


class MemoryReviewCreate(BaseModel):
    project: str = Field(default="default", pattern="^[a-z0-9][a-z0-9_-]{0,39}$")
    verdict: str = Field(pattern="^(useful|outdated|incorrect)$")
    note: str | None = Field(default=None, max_length=500)


class OrchestratorCreate(BaseModel):
    goal: str = Field(min_length=10, max_length=8000)
    project: str = Field(default="default", pattern="^[a-z0-9][a-z0-9_-]{0,39}$")
    max_tasks: int = Field(default=5, ge=2, le=6)
    max_concurrency: int = Field(default=2, ge=1, le=3)


class TeamContextCreate(BaseModel):
    project: str = Field(default="default", pattern="^[a-z0-9][a-z0-9_-]{0,39}$")
    title: str = Field(min_length=2, max_length=120)
    content: str = Field(min_length=2, max_length=3000)
    scope: str = Field(default="team", pattern="^(team|task)$")
    task_key: str | None = Field(default=None, max_length=40)


class CouncilDeliberationCreate(BaseModel):
    goal: str = Field(min_length=10, max_length=8000)
    project: str = Field(default="default", pattern="^[a-z0-9][a-z0-9_-]{0,39}$")
    max_agents: int = Field(default=3, ge=2, le=3)


class RegisterCreate(BaseModel):
    email: str
    password: str

class LoginCreate(BaseModel):
    email: str
    password: str


class JobRetryCreate(BaseModel):
    max_attempts: int = Field(default=3, ge=1, le=5)


class BenchmarkRunCreate(BaseModel):
    provider_id: int = Field(ge=1)
    max_models: int = Field(default=3, ge=1, le=3)
    categories: list[str] = Field(default_factory=list, max_length=7)


class ResearchSearchConfigCreate(BaseModel):
    api_key: str = Field(min_length=10, max_length=500)

class ResearchSearchCreate(BaseModel):
    query: str = Field(min_length=3, max_length=300)
    count: int = Field(default=8, ge=1, le=10)
    allowed_domains: list[str] = Field(default_factory=list, max_length=10)


class AgentTaskFeedbackCreate(BaseModel):
    rating: int = Field(strict=True, ge=1, le=5)
    note: str | None = Field(default=None, max_length=500)


class SpecialistAgentMemoryCreate(BaseModel):
    project: str = Field(default="default", pattern="^[a-z0-9][a-z0-9_-]{0,39}$")
    kind: str = Field(default="lesson", pattern="^(lesson|preference|decision|fact)$")
    title: str = Field(min_length=2, max_length=120)
    content: str = Field(min_length=2, max_length=3000)


class SpecialistAgentConfigUpdate(BaseModel):
    tool_policy: str = Field(pattern="^(text-only|verified-native-tools-only)$")
    allowed_tools: list[str] = Field(default_factory=list, max_length=3)
    max_tool_calls: int = Field(default=0, ge=0, le=3)
