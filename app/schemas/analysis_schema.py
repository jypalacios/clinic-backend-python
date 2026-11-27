from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints


class AnalysisAssignment(BaseModel):
    id_tipo_appointment: int = Field(gt=0)
    id_hc_detalle: int = Field(gt=0)


class AnalysisDetailCreate(BaseModel):
    id_tipo_appointment: int = Field(gt=0)
    id_hc_general: int = Field(gt=0)
    detalle: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class AnalysisDetailCreated(BaseModel):
    id_hc_detalle: int


class AppointmentTypeOut(BaseModel):
    id_tipo_appointment: int
    nom_tipo_appointment: str


class AnalysisGroupOut(BaseModel):
    id_hcgeneral: int
    det_hcgeneral: str


class AnalysisDetailOut(BaseModel):
    id_hc_detalle: int
    id_hc_general: int
    detalle: str
    general: str


class AnalysisAssignmentOut(BaseModel):
    id_hc_appointment: int
    id_tipo_appointment: int
    nom_tipo_appointment: str
    id_hc_detalle: int
    det_hc_general: str
