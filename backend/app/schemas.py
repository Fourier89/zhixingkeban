from typing import Literal
from pydantic import BaseModel as PydanticBaseModel, ConfigDict, Field, model_validator


class BaseModel(PydanticBaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


class Task(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    edition: str = Field(min_length=1, max_length=100)
    volume: str = Field(min_length=1, max_length=30)
    unit: str = Field(min_length=1, max_length=100)
    task_type: Literal['阅读理解', '词句理解', '片段表达']
    goal: str = Field(min_length=2, max_length=1000)
    minutes: int = Field(ge=10, le=90)
    learning_context: str = Field(min_length=2, max_length=3000)


class Knowledge(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    edition: str = Field(min_length=1, max_length=100)
    volume: str = Field(min_length=1, max_length=30)
    unit: str = Field(min_length=1, max_length=100)
    source: str = Field(min_length=1, max_length=500)
    authorization: str = Field(min_length=1, max_length=500)
    content: str = Field(min_length=10, max_length=10000)


class Activity(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    minutes: int = Field(ge=1, le=90)
    instruction: str = Field(min_length=1, max_length=2000)
    question: str = Field(min_length=1, max_length=1000)
    check: str = Field(min_length=1, max_length=1000)


class Citation(BaseModel):
    document_id: str
    quote: str = Field(min_length=1, max_length=1000)


class Content(BaseModel):
    goal: str = Field(min_length=1, max_length=1000)
    summary: str = Field(min_length=1, max_length=2000)
    activities: list[Activity] = Field(min_length=1, max_length=10)
    citations: list[Citation] = Field(min_length=1, max_length=10)
    cautions: list[str] = Field(max_length=10)


class Feedback(BaseModel):
    plan_id: str
    total: int = Field(ge=1, le=100)
    valid: int = Field(ge=0, le=100)
    achieved: int = Field(ge=0, le=100)
    evidence: str = Field(min_length=2, max_length=3000)
    observation: str = Field(min_length=2, max_length=3000)

    @model_validator(mode='after')
    def counts(self):
        if not self.achieved <= self.valid <= self.total:
            raise ValueError('须满足：达成人数 ≤ 有效回答人数 ≤ 检测人数')
        return self


class Generate(BaseModel):
    mode: Literal['lesson', 'improvement'] = 'lesson'
    feedback_id: str | None = None
    request_key: str = Field(min_length=8, max_length=100)
