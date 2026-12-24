from pydantic import BaseModel, Field, field_validator


class AntecedentInput(BaseModel):
    det_cli_antecedente: str = Field(min_length=1, max_length=255)
    activo: bool = True
    secuencia: int | None = Field(default=None, ge=1)

    @field_validator("det_cli_antecedente")
    @classmethod
    def strip_antecedent_detail(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("El detalle no puede estar vacío.")
        return value


class SubAntecedentInput(BaseModel):
    id_cli_antecedente: int = Field(gt=0)
    det_sub_antecedente: str = Field(min_length=1, max_length=255)
    id_espect: int = Field(gt=0)
    activo: bool = True
    secuencia: int | None = Field(default=None, ge=1)

    @field_validator("det_sub_antecedente")
    @classmethod
    def strip_detail(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("El detalle no puede estar vacío.")
        return value


class SubAntecedentLevel1Input(BaseModel):
    id_sub_antecedente: int = Field(gt=0)
    det_sub_l1_antecedente: str = Field(min_length=1, max_length=255)
    activo: bool = True
    secuencia: int | None = Field(default=None, ge=1)

    @field_validator("det_sub_l1_antecedente")
    @classmethod
    def strip_level1_detail(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("El detalle no puede estar vacío.")
        return value


class AntecedentOut(AntecedentInput):
    id_cli_antecedente: int


class SubAntecedentLevel1Out(SubAntecedentLevel1Input):
    id_sub_l1_antecedente: int
    det_sub_antecedente: str | None = None
    det_cli_antecedente: str | None = None


class AntecedentSpecialtyOut(BaseModel):
    id_espect: int
    nom_espect: str


class SubAntecedentOut(SubAntecedentInput):
    id_sub_antecedente: int
    det_cli_antecedente: str
    nom_espect: str
