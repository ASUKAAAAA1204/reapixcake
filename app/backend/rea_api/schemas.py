"""数据模型：与像素蛋糕工程态（toningJsonStr / craft.json）对齐。"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


Curve = list[list[float]]


class WhiteBalance(BaseModel):
    # 对应 TempTint.frag: u_temp / u_tint
    temp: float = Field(0.0, ge=-1.0, le=1.0)
    tint: float = Field(0.0, ge=-1.0, le=1.0)


class Tone(BaseModel):
    # 对应 ACR 影调曲线 ToneCurvePV2012
    exposure: float = Field(0.0, ge=-5.0, le=5.0)
    contrast: float = Field(0.0, ge=-1.0, le=1.0)
    highlights: float = Field(0.0, ge=-1.0, le=1.0)
    shadows: float = Field(0.0, ge=-1.0, le=1.0)
    whites: float = Field(0.0, ge=-1.0, le=1.0)
    blacks: float = Field(0.0, ge=-1.0, le=1.0)


class Levels(BaseModel):
    # Levels{R,G,B,RGB}{SrcMin,DstMin,DstMax}
    black: float = Field(0.0, ge=0.0, le=1.0)
    white: float = Field(1.0, ge=0.0, le=1.0)
    gamma: float = Field(1.0, ge=0.2, le=5.0)
    r_black: float = 0.0
    r_white: float = 1.0
    g_black: float = 0.0
    g_white: float = 1.0
    b_black: float = 0.0
    b_white: float = 1.0


class Curves(BaseModel):
    # ToneCurvePV2012{Red,Green,Blue,Luma}：控制点 [[x, y], ...]，x/y ∈ [0,1]
    luma: Curve = []
    red: Curve = []
    green: Curve = []
    blue: Curve = []


class HSL(BaseModel):
    # HSLTuner{8 色} × {Hue, Saturation, Luminance}，取值 -1..1
    red: list[float] = [0.0, 0.0, 0.0]
    orange: list[float] = [0.0, 0.0, 0.0]
    yellow: list[float] = [0.0, 0.0, 0.0]
    green: list[float] = [0.0, 0.0, 0.0]
    aqua: list[float] = [0.0, 0.0, 0.0]
    blue: list[float] = [0.0, 0.0, 0.0]
    purple: list[float] = [0.0, 0.0, 0.0]
    magenta: list[float] = [0.0, 0.0, 0.0]

    def items(self):
        return [
            ("red", 0.0), ("orange", 30.0), ("yellow", 60.0), ("green", 120.0),
            ("aqua", 180.0), ("blue", 240.0), ("purple", 270.0), ("magenta", 315.0),
        ]


class GradingZone(BaseModel):
    hue: float = Field(0.0, ge=0.0, le=360.0)
    sat: float = Field(0.0, ge=0.0, le=1.0)
    luma: float = Field(0.0, ge=-1.0, le=1.0)


class ColorGrading(BaseModel):
    # ColorGrading{Shadows,Midtones,Highlights,Global}{Sat,Hue,Luma}
    shadows: GradingZone = GradingZone()
    midtones: GradingZone = GradingZone()
    highlights: GradingZone = GradingZone()
    global_: GradingZone = Field(GradingZone(), alias="global")
    blending: float = Field(0.5, ge=0.0, le=1.0)
    balance: float = Field(0.0, ge=-1.0, le=1.0)

    model_config = {"populate_by_name": True}


class Detail(BaseModel):
    # 质感/锐化/降噪
    clarity: float = Field(0.0, ge=-1.0, le=1.0)
    texture: float = Field(0.0, ge=-1.0, le=1.0)
    sharpen: float = Field(0.0, ge=0.0, le=1.0)
    denoise: float = Field(0.0, ge=0.0, le=1.0)


class FilterRef(BaseModel):
    # pf=90098 资源槽 / pf=300 强度槽
    id: str | None = None
    intensity: float = Field(0.0, ge=0.0, le=1.0)


class AdjustParams(BaseModel):
    """一个图层（craft.json type 1/20）的全部调色参数。"""

    wb: WhiteBalance = WhiteBalance()
    tone: Tone = Tone()
    levels: Levels = Levels()
    curves: Curves = Curves()
    hsl: HSL = HSL()
    grading: ColorGrading = ColorGrading()
    detail: Detail = Detail()
    saturation: float = Field(0.0, ge=-1.0, le=1.0)
    vibrance: float = Field(0.0, ge=-1.0, le=1.0)
    filter: FilterRef = FilterRef()
    vignette: float = Field(0.0, ge=-1.0, le=1.0)
    grain: float = Field(0.0, ge=0.0, le=1.0)


class LocalAdjustment(BaseModel):
    """后调色局部层：Local[].MaskID（MainBody / Background）+ 128 参数。"""

    id: str
    mask_id: Literal["MainBody", "Background", "Manual"] = "MainBody"
    visible: bool = True
    opacity: float = Field(0.0, ge=0.0, le=1.0)
    feather: float = Field(12.0, ge=0.0, le=200.0)
    params: AdjustParams = AdjustParams()


class Layer(BaseModel):
    """craft.json 图层栈：type=1 背景，type=20 AI 层，type=30 精修层。"""

    id: str
    type: int
    name: str
    kind: Literal["background", "retouch", "generative", "effect"] = "background"
    visible: bool = True
    opacity: float = Field(1.0, ge=0.0, le=1.0)
    blend: Literal["normal", "screen", "soft-light", "overlay", "multiply"] = "normal"
    asset: str | None = None
    mask: str | None = None
    effect: dict | None = None
    params: AdjustParams = AdjustParams()


class HistoryEntry(BaseModel):
    id: str
    label: str
    tool: str
    ts: float
    state: dict


class ImageInfo(BaseModel):
    id: str
    name: str
    width: int
    height: int
    src: str
    thumb: str
    mark: int = 0
    raw: bool = False
    bits: int = 8
