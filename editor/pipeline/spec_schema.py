from typing import Literal
from pydantic import BaseModel, Field

RenderEngine = Literal["hyperframes", "remotion", "pulsecut"]
RenderQuality = Literal["draft", "delivery", "high"]
LayoutMode = Literal["full_vertical", "blurred_backdrop", "face_track", "split_screen"]
TemplateName = Literal[
    "podcast_wide_blur",
    "podcast_speaker_lock",
    "podcast_split_dual",
    "tech_explainer_clean",
    "cinematic_locked_center",
]


class WatermarkCrop(BaseModel):
    top: int = 0
    bottom: int = 0
    left: int = 0
    right: int = 0


class CutSegment(BaseModel):
    start_sec: float = Field(ge=0)
    end_sec: float = Field(gt=0)
    zoom: float = Field(default=1.0, ge=1.0, le=1.35)


class HookConfig(BaseModel):
    headline: str = ""
    subtext: str = ""
    duration_sec: float = Field(default=3.0, ge=0.0, le=6.0)


class WordTimestamp(BaseModel):
    word: str
    start: float
    end: float


class CalloutCard(BaseModel):
    text: str
    start_sec: float = Field(default=0.0, ge=0.0)
    duration_sec: float = Field(default=1.5, ge=0.0)


class FactSource(BaseModel):
    claim: str
    source_url: str


class SfxCue(BaseModel):
    id: str
    at_sec: float = Field(ge=0.0)
    volume: float | None = None
    in_gap: bool = False
    label: str = ""


class AudioMixConfig(BaseModel):
    music_bed: str | None = None
    music_volume: float = 0.08
    sfx_cues: list[SfxCue] = Field(default_factory=list)
    allow_intro_sfx: bool = False


class AudioConfig(BaseModel):
    normalize_lufs: float = -14.0
    bgm_path: str | None = None
    bgm_volume: float = Field(default=0.12, ge=0.0, le=0.5)


class EditSpec(BaseModel):
    channel_slug: str
    lead_id: str
    engine: RenderEngine = "hyperframes"
    quality: RenderQuality = "delivery"
    theme: str = "tech-ai"
    layout_mode: LayoutMode = "blurred_backdrop"
    template: TemplateName | None = None
    source_video_path: str
    secondary_video_path: str | None = None
    prepared_video_path: str | None = None
    prepared_audio_path: str | None = None
    duration_sec: float = 0.0
    fps: int = 30
    watermark_crop: WatermarkCrop = Field(default_factory=WatermarkCrop)
    cuts: list[CutSegment] = Field(default_factory=list)
    hook: HookConfig = Field(default_factory=HookConfig)
    hook_shape: str = ""
    callouts: list[CalloutCard] = Field(default_factory=list)
    fact_sources: list[FactSource] = Field(default_factory=list)
    captions: list[WordTimestamp] = Field(default_factory=list)
    audio: AudioConfig = Field(default_factory=AudioConfig)
    audio_mix: AudioMixConfig = Field(default_factory=AudioMixConfig)
    # Debug guide boxes must never be baked into a delivery render.
    show_safe_zone: bool = False
    output_basename: str | None = None

    def resolved_basename(self) -> str:
        return self.output_basename or f"{self.channel_slug}_{self.lead_id}"
