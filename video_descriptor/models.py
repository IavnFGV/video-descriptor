from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

# The recognizer gave no end for the reply. This is missing timing, never a position in the recording.
UNKNOWN_END = -1


def _known_or_missing(value: float) -> float:
    if value != UNKNOWN_END and not value >= 0:
        raise ValueError("Конец должен быть неотрицательным или -1, если он не определён")
    return value


End = Annotated[float, AfterValidator(_known_or_missing)]


class Source(BaseModel):
    id: str
    start: float = Field(ge=0)
    end: End
    text: str
    image: str | None = None

    def evidence(self) -> dict:
        """Fields for a model request; a missing end is left out, not sent as a time."""
        return self.model_dump(exclude={"image"} if self.end >= 0 else {"image", "end"})


def span_end(sources) -> float:
    """Latest real end, or UNKNOWN_END when a reply without an end starts at or after it."""
    end = max((source.end for source in sources if source.end >= 0), default=UNKNOWN_END)
    return UNKNOWN_END if any(source.end < 0 and source.start >= end for source in sources) else end


def span_label(start: float, end: float) -> str:
    """Progress text for an interval in seconds."""
    return f"{start:.0f}–{end:.0f} сек" if end >= 0 else f"с {start:.0f} сек, конец не определён"


class Note(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str
    explanation: str
    steps: list[str]
    limitations: list[str]
    source_ids: list[str] = Field(min_length=1)


class QuizOption(BaseModel):
    label: str
    text: str


class Quiz(BaseModel):
    question: str
    options: list[QuizOption]
    correct_option: str | None
    explanation: str

    @model_validator(mode="after")
    def check_answer(self):
        if self.correct_option is not None and self.correct_option not in {
            option.label for option in self.options
        }:
            raise ValueError("Ответ должен совпадать с меткой существующего варианта")
        return self


class VideoSection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(description="Type of the observed content, named by the model")
    title: str
    items: list[str]
    source_ids: list[str] = Field(min_length=1)
    visual_evidence: str = ""
    quiz: Quiz | None = None


class Chapter(VideoSection):
    start: float = Field(ge=0)
    end: End


class Notes(BaseModel):
    model_config = ConfigDict(extra="forbid")
    notes: list[Note]
    sections: list[VideoSection] = Field(default_factory=list)
    context_summary: str = Field(default="", description="Russian summary of this block, at most 20 words")
    lecture_plan: list[str] = Field(default_factory=list, description="Explicit lecture agenda visible in current sources, or []")
