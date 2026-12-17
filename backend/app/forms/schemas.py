import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

class FormFieldInfo(BaseModel):
    field_id: str
    tag: str
    type: str = "text"
    name: Optional[str] = None
    label: Optional[str] = None
    placeholder: Optional[str] = None
    autocomplete: Optional[str] = None
    required: bool = False
    current_value: Optional[str] = None
    options: List[Dict[str, str]] = Field(default_factory=list)
    selector: str

class DetectedForm(BaseModel):
    form_id: str
    name: Optional[str] = None
    action: Optional[str] = None
    method: str = "POST"
    fields: List[FormFieldInfo] = Field(default_factory=list)
    submit_button_selector: Optional[str] = None

class FieldMatch(BaseModel):
    field: FormFieldInfo
    matched_profile_key: Optional[str] = None
    value_to_fill: Optional[Any] = None
    confidence: float = 0.0
    match_reason: str = ""

class FormInspectionResult(BaseModel):
    url: str
    forms_count: int
    fields_count: int
    forms: List[DetectedForm] = Field(default_factory=list)
    standalone_fields: List[FormFieldInfo] = Field(default_factory=list)
    matches: List[FieldMatch] = Field(default_factory=list)

class FormAutofillRequest(BaseModel):
    url: str
    profile_id: Optional[int] = None
    custom_profile: Optional[Dict[str, Any]] = None
    dry_run: bool = True
    auto_submit: bool = False
    wait_selector: Optional[str] = None

class FormAutofillResult(BaseModel):
    url: str
    dry_run: bool
    submitted: bool
    fields_detected: int
    fields_matched: int
    fields_filled: int
    execution_log: List[str] = Field(default_factory=list)
    matches: List[FieldMatch] = Field(default_factory=list)
    before_screenshot: Optional[str] = None
    after_screenshot: Optional[str] = None
    error: Optional[str] = None

# Profiles
class ProfileBase(BaseModel):
    name: str
    is_default: bool = False
    data: Dict[str, Any]

class ProfileCreate(ProfileBase):
    pass

class ProfileUpdate(BaseModel):
    name: Optional[str] = None
    is_default: Optional[bool] = None
    data: Optional[Dict[str, Any]] = None

class ProfileResponse(ProfileBase):
    id: int
    created_at: datetime.datetime
    updated_at: datetime.datetime

    model_config = {"from_attributes": True}

class ProfileConflict(BaseModel):
    key: str
    existing_value: Any
    new_value: Any

class ProfileUploadResponse(BaseModel):
    profile: ProfileResponse
    extracted_data: Dict[str, Any]
    raw_snippet: str
    message: str
    added_fields: List[str] = Field(default_factory=list)
    conflicts: List[ProfileConflict] = Field(default_factory=list)

class InteractiveSessionRequest(BaseModel):
    url: str
    profile_id: Optional[int] = None
    custom_profile: Optional[Dict[str, Any]] = None

class InteractiveSessionResponse(BaseModel):
    status: str
    url: str
    profile_name: str
    message: str
