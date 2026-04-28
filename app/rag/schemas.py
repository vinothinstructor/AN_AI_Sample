from __future__ import annotations

from pydantic import BaseModel, Field, field_validator, model_validator


# ── Retrieval output schemas ──────────────────────────────────────────────────


class ColumnContext(BaseModel):
    """A single column retrieved as relevant context for a query."""

    table_id: int
    schema_name: str
    table_name: str
    column_name: str
    data_type: str
    description: str
    synonyms: list[str]
    sample_values: list[str]
    is_sensitive: bool
    is_filter_required: bool
    distance: float


class ExampleContext(BaseModel):
    """A curated NL→SQL example retrieved as few-shot context."""

    id: int
    nl_prompt: str
    sql: str
    sql_dialect: str
    tags: list[str]
    difficulty: str | None
    distance: float


class TableContext(BaseModel):
    """Summary of a warehouse table referenced in retrieved columns."""

    table_id: int
    schema_name: str
    table_name: str
    business_name: str
    description: str
    tenant_scoped: bool
    columns: list[ColumnContext]


class RetrievalContext(BaseModel):
    """Full context bundle passed from the RAG layer to the LLM prompt builder."""

    tables: list[TableContext]
    examples: list[ExampleContext]
    query: str


# ── Seed / sync report ────────────────────────────────────────────────────────


class SyncReport(BaseModel):
    """Outcome of a single metadata sync run."""

    tables_upserted: int = 0
    tables_deactivated: int = 0
    columns_upserted: int = 0
    columns_deactivated: int = 0
    examples_upserted: int = 0
    examples_deactivated: int = 0
    embeddings_computed: int = 0
    embeddings_skipped: int = 0
    errors: list[str] = Field(default_factory=list)
    dry_run: bool = False

    @property
    def has_errors(self) -> bool:
        return len(self.errors) > 0


# ── YAML source-of-truth validation schemas ───────────────────────────────────


class ColumnSchema(BaseModel):
    """One column entry in tables.yaml."""

    column_name: str = Field(min_length=1)
    data_type: str = Field(min_length=1)
    description: str = Field(min_length=1)
    synonyms: list[str] = Field(default_factory=list)
    sample_values: list[str] = Field(default_factory=list)
    is_sensitive: bool = False
    is_filter_required: bool = False
    is_active: bool = True

    @field_validator("column_name", "data_type", "description", mode="before")
    @classmethod
    def strip_whitespace(cls, v: object) -> object:
        if isinstance(v, str):
            return v.strip()
        return v


class TableSchema(BaseModel):
    """One table entry in tables.yaml."""

    schema_name: str = Field(min_length=1)
    table_name: str = Field(min_length=1)
    business_name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    tenant_scoped: bool
    is_active: bool = True
    columns: list[ColumnSchema] = Field(min_length=1)

    @field_validator("schema_name", "table_name", "business_name", "description", mode="before")
    @classmethod
    def strip_whitespace(cls, v: object) -> object:
        if isinstance(v, str):
            return v.strip()
        return v

    @model_validator(mode="after")
    def _unique_column_names(self) -> TableSchema:
        names = [c.column_name for c in self.columns]
        if len(names) != len(set(names)):
            dupes = {n for n in names if names.count(n) > 1}
            raise ValueError(f"Duplicate column names in {self.table_name}: {dupes}")
        return self


class TablesFileSchema(BaseModel):
    """Root schema for tables.yaml."""

    tables: list[TableSchema] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_table_fqns(self) -> TablesFileSchema:
        fqns = [f"{t.schema_name}.{t.table_name}" for t in self.tables]
        if len(fqns) != len(set(fqns)):
            dupes = {n for n in fqns if fqns.count(n) > 1}
            raise ValueError(f"Duplicate table FQNs in tables.yaml: {dupes}")
        return self


class ExampleSchema(BaseModel):
    """One example entry in examples.yaml."""

    nl_prompt: str = Field(min_length=1)
    sql: str = Field(min_length=1)
    sql_dialect: str = "postgres"
    tags: list[str] = Field(default_factory=list)
    difficulty: str | None = None
    is_active: bool = True

    @field_validator("nl_prompt", "sql", mode="before")
    @classmethod
    def strip_whitespace(cls, v: object) -> object:
        if isinstance(v, str):
            return v.strip()
        return v

    @field_validator("difficulty", mode="before")
    @classmethod
    def validate_difficulty(cls, v: object) -> object:
        if v is None:
            return v
        if isinstance(v, str) and v in ("easy", "medium", "hard"):
            return v
        raise ValueError(f"difficulty must be one of easy/medium/hard, got {v!r}")


class ExamplesFileSchema(BaseModel):
    """Root schema for examples.yaml."""

    examples: list[ExampleSchema] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_nl_prompts(self) -> ExamplesFileSchema:
        prompts = [e.nl_prompt for e in self.examples]
        if len(prompts) != len(set(prompts)):
            dupes = {p for p in prompts if prompts.count(p) > 1}
            raise ValueError(f"Duplicate nl_prompt values in examples.yaml: {dupes}")
        return self
