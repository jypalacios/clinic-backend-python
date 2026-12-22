from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints


class AnalysisAssignment(BaseModel):
    id_tipo_appointment: int = Field(gt=0)
    id_hc_detalle: int = Field(gt=0)


class AnalysisDetailCreate(BaseModel):
    id_tipo_appointment: int = Field(gt=0)
    id_hc_general: int = Field(gt=0)
    detalle: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
    activo: bool = True


class AnalysisDetailUpdate(BaseModel):
    id_hc_general: int | None = Field(default=None, gt=0)
    detalle: Annotated[str | None, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)] = None
    activo: bool | None = None


class AnalysisGroupCreate(BaseModel):
    det_hcgeneral: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
    id_espect: int = Field(gt=0)
    activo: bool = True


class AnalysisGroupUpdate(BaseModel):
    det_hcgeneral: Annotated[str | None, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)] = None
    id_espect: int | None = Field(default=None, gt=0)
    activo: bool | None = None


class AnalysisDetailCreated(BaseModel):
    id_hc_detalle: int


class AppointmentTypeOut(BaseModel):
    id_tipo_appointment: int
    nom_tipo_appointment: str


class AnalysisGroupOut(BaseModel):
    id_hcgeneral: int
    det_hcgeneral: str
    id_espect: int | None = None
    activo: bool
    usu_creacion: int | None = None
    usuario_creacion: str | None = None
    fec_creacion: datetime | None = None
    usu_modificacion: int | None = None
    usuario_modificacion: str | None = None
    fec_modificacion: datetime | None = None


class AnalysisDetailOut(BaseModel):
    id_hc_detalle: int
    id_hc_general: int
    detalle: str
    general: str
    activo: bool


class AnalysisAssignmentOut(BaseModel):
    id_hc_appointment: int
    id_tipo_appointment: int
    nom_tipo_appointment: str
    id_hc_detalle: int
    det_hc_general: str
